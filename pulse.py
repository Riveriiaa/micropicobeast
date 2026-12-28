from machine import ADC, Pin, PWM
from math import sqrt
from fifo import Fifo
from piotimer import Piotimer
from sma_filter import SMAFilter
from settings import (
    adc_pin, led_pin, sample_rate, fifo_size, oled_width,
    min_bpm, max_bpm, no_beat_timeout_ms, hrv_duration_seconds,
    calibration_samples, min_amplitude, interval_history,
    led_brightness, led_frequency, filter_window, reset_ratio,
    interval_tolerance, milliseconds_per_second, seconds_per_minute,
    min_hrv_intervals, ppg_sample_step
)

class ADCSampler:
    # Set up the ADC, FIFO and timer.
    def __init__(self):
        self._adc = ADC(adc_pin)
        self.samples = Fifo(fifo_size)
        self._sampling_paused = True
        self._timer = Piotimer(
            mode=Piotimer.PERIODIC,
            freq=sample_rate,
            callback=self._handler
        )

    # Read a sensor value and put it in the FIFO.
    def _handler(self, timer_id):
        if self._sampling_paused:
            return
        next_head = (self.samples.head + 1) % self.samples.size
        if next_head == self.samples.tail:
            self.samples.dc += 1
        else:
            self.samples.put(self._adc.read_u16())

    # Pause sampling during blocking network operations and discard stale samples.
    def pause(self):
        self._sampling_paused = True
        self._clear_samples()

    def resume(self):
        self._clear_samples()
        self._sampling_paused = False

    def _clear_samples(self):
        while not self.samples.empty():
            self.samples.get()


class HeartRateMonitor:
    # Set up the LED and reset the monitor.
    def __init__(self):
        self._led = PWM(Pin(led_pin))
        self._led.freq(led_frequency)
        self.reset()

    # Reset the monitor for a new measurement.
    def reset(self):
        self._sample_number = 0
        self.ppg_samples = []
        self._filter = SMAFilter(window_size=filter_window)
        self._values = []
        self._signal_valid = False
        self._threshold = 0
        self._reset_level = 0
        self.hrv_done = False
        self._clear_beats()

    # Clear heartbeat data and turn off the LED.
    def _clear_beats(self):
        self._ready = False
        self._last_pulse = None
        self._last_valid_sample = None
        self._intervals = []
        self.bpm = None
        self._led_on = False
        self._led.duty_u16(0)
        self._reset_hrv()

    # Clear unfinished HRV data.
    def _reset_hrv(self):
        if not self.hrv_done:
            self.ppi_intervals_ms = []
            self._hrv_start_sample = None
            self.hrv_results = None

    # Calculate mean PPI, mean HR, RMSSD and SDNN.
    def calculate_hrv(self):
        ppi = self.ppi_intervals_ms
        count = len(ppi)

        if not self.hrv_done or count < min_hrv_intervals:
            return None

        mean_ppi = sum(ppi) / count
        mean_hr = seconds_per_minute * milliseconds_per_second / mean_ppi
        rmssd = self._calculate_rmssd(ppi)
        sdnn = self._calculate_sdnn(ppi, mean_ppi)
        return mean_ppi, mean_hr, rmssd, sdnn

    # Calculate RMSSD from differences between pulse intervals.
    def _calculate_rmssd(self, ppi):
        # Sum of squared differences for RMSSD
        difference_sum = 0
        for i in range(1, len(ppi)):
            difference = ppi[i] - ppi[i - 1]
            difference_sum += difference * difference
        return sqrt(difference_sum / (len(ppi) - 1))

    # Calculate SDNN from pulse intervals.
    def _calculate_sdnn(self, ppi, mean_ppi):
        # Sum of squared deviations for SDNN
        deviation_sum = 0
        for value in ppi:
            deviation = value - mean_ppi
            deviation_sum += deviation * deviation
        return sqrt(deviation_sum / (len(ppi) - 1))

    # Get the time left for HRV measurement.
    def hrv_seconds_left(self):
        if self._hrv_start_sample is None:
            return None

        elapsed = (self._sample_number - self._hrv_start_sample) // sample_rate
        return max(0, hrv_duration_seconds - elapsed)

    # Collect pulse intervals and finish HRV after enough time.
    def _record_hrv(self, gap, current):
        if self.hrv_done:
            return

        if self._hrv_start_sample is None:
            if self._last_valid_sample == current:
                self._hrv_start_sample = current
            return

        ppi_ms = gap * milliseconds_per_second // sample_rate
        self.ppi_intervals_ms.append(round(ppi_ms))
        elapsed = current - self._hrv_start_sample

        if elapsed >= sample_rate * hrv_duration_seconds:
            self.hrv_done = True
            self.hrv_results = self.calculate_hrv()
            print("HRV recorded:", len(self.ppi_intervals_ms))
            print("HRV:", self.hrv_results)

    # Update the levels used to detect heartbeats.
    def _update_threshold(self):
        if len(self._values) < calibration_samples:
            return

        minimum = min(self._values)
        maximum = max(self._values)
        amplitude = maximum - minimum
        self._values = []
        self._signal_valid = amplitude >= min_amplitude

        if self._signal_valid:
            self._threshold = (minimum + maximum) / 2
            self._reset_level = self._threshold - amplitude * reset_ratio
        else:
            self._clear_beats()

    # Filter sensor data and detect heartbeats.
    def process(self, sample):
        self._sample_number += 1
        value = self._filter.update(sample)

        # Save samples for the PPG graph
        if self._sample_number % ppg_sample_step == 0:
            self.ppg_samples.append(value)
            if len(self.ppg_samples) > oled_width:
                self.ppg_samples.pop(0)
        self._values.append(value)
        self._update_threshold()

        if not self._signal_valid:
            return False

        if value < self._reset_level:
            self._ready = True
        elif self._ready and value >= self._threshold:
            self._ready = False
            return self._register_beat()

        return False

    # Register a heartbeat and update the results.
    def _register_beat(self):
        current = self._sample_number
        if self._last_pulse is None:
            self._last_pulse = current
            self._toggle_led()
            return True
        gap = current - self._last_pulse
        if not self._is_valid_interval(gap, current):
            return False
        self._last_pulse = current
        self._toggle_led()
        self._save_interval(gap)
        self._update_bpm(current)
        self._record_hrv(gap, current)
        return True

    # Check if the pulse interval is valid.
    def _is_valid_interval(self, gap, current):
        min_interval = sample_rate * seconds_per_minute // max_bpm
        max_interval = sample_rate * seconds_per_minute // min_bpm
        if gap < min_interval:
            return False
        if gap > max_interval:
            self._last_pulse = current
            self._intervals = []
            self._reset_hrv()
            return False
        return True

    # Keep the latest pulse intervals.
    def _save_interval(self, gap):
        self._intervals.append(gap)
        if len(self._intervals) > interval_history:
            self._intervals.pop(0)

    # Update BPM when pulse intervals are stable.
    def _update_bpm(self, current):
        if len(self._intervals) != interval_history:
            return
        minimum = min(self._intervals)
        spread = max(self._intervals) - minimum
        if spread <= minimum * interval_tolerance:
            average = sum(self._intervals) / len(self._intervals)
            self.bpm = round(seconds_per_minute * sample_rate / average)
            self._last_valid_sample = current

    # Turn the LED on or off.
    def _toggle_led(self):
        self._led_on = not self._led_on

        if self._led_on:
            self._led.duty_u16(led_brightness)
        else:
            self._led.duty_u16(0)

    # Clear old data when no valid heartbeat is found.
    def check_timeout(self):
        timeout = sample_rate * no_beat_timeout_ms // milliseconds_per_second

        if self._last_pulse is not None:
            if self._sample_number - self._last_pulse >= timeout:
                self._clear_beats()
                return

        if self._last_valid_sample is not None:
            if self._sample_number - self._last_valid_sample >= timeout:
                self.bpm = None
                self._last_valid_sample = None
