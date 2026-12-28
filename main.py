import time
import network
import micropython
from machine import Pin
from display import PulseDisplay
from pulse import ADCSampler, HeartRateMonitor
from settings import (button_pin, rot_a_pin, rot_b_pin, welcome_ms,
                      preparing_ms, display_update_ms, button_debounce_ms,
                      hr_option, hrv_option, kubios_option, history_option,
                      kubios_page_count, kubios_heart_rate_page,
                      heart_pulse_ms, welcome_update_ms, history_filename,
                      history_max_entries, history_field_count,
                      patient_visible_count,
                      menu_columns, menu_rows, animation_max_progress,
                      wifi_retry_ms, ntp_retry_ms, kubios_wifi_retry_ms)
import wlan_settings
from kubios import Kubios
from kubios_displays import KubiosDisplays

micropython.alloc_emergency_exception_buf(200)

class PulseApp:
    # Initialize the application and its hardware components.
    def __init__(self):
        self._init_controls()
        self._init_variables()
        self._display = PulseDisplay()
        self._kubios_displays = KubiosDisplays(self._display)
        self._display.welcome()
        self._kubios = Kubios()
        self._sync_time()
        self._sampler = ADCSampler()
        self._monitor = HeartRateMonitor()
        self._init_timing()

    # Set up the button and rotary encoder pins.
    def _init_controls(self):
        self._button = Pin(button_pin, Pin.IN, Pin.PULL_UP)
        self._rot_a = Pin(rot_a_pin, Pin.IN, Pin.PULL_UP)
        self._rot_b = Pin(rot_b_pin, Pin.IN, Pin.PULL_UP)
        self._rot_previous = self._rot_a.value()

    # Initialize menu, history and patient selection variables.
    def _init_variables(self):
        self._selected = hr_option
        self._history_entries = []  # List of saved measurements
        self._history_index = 0  # Currently displayed measurement
        self._history_details = False  # True when a saved record is open
        self._kubios_page = kubios_heart_rate_page
        self._kubios_response = None
        self._patients = []
        self._patient_selected = 0
        self._patient_scroll = 0
        self._patient_id = None
        self._patient_list_unavailable = False
        self._wlan = None
        self._next_wifi_attempt = 0
        self._next_time_sync = 0
        self._reported_sample_drops = 0

    # Get the correct date and time for saved measurements.
    def _sync_time(self):
        self._time_synced = False
        self._wlan = network.WLAN(network.STA_IF)
        self._wlan.active(True)
        self._next_wifi_attempt = time.ticks_ms()

    # Retry Wi-Fi and synchronize the clock without blocking the application loop.
    def _maintain_wifi(self, now):
        if self._state == "measuring":
            return

        if self._wlan.isconnected():
            if not self._time_synced and time.ticks_diff(
                now, self._next_time_sync
            ) >= 0:
                self._sync_clock(now)
            return

        if time.ticks_diff(now, self._next_wifi_attempt) >= 0:
            self._connect_wifi(now)

    # Attempt Wi-Fi connection and schedule the next retry.
    def _connect_wifi(self, now):
        self._next_wifi_attempt = time.ticks_add(now, wifi_retry_ms)
        self._sampler.pause()
        try:
            self._wlan.connect(wlan_settings.SSID, wlan_settings.PASSWORD)
            print("Connecting to Wi-Fi...")
        except OSError as error:
            print("Wi-Fi connection attempt failed:", error)
        finally:
            self._resume_sampler_if_measuring()

    # Synchronize time and schedule another attempt if NTP is unavailable.
    def _sync_clock(self, now):
        self._next_time_sync = time.ticks_add(now, ntp_retry_ms)
        self._sampler.pause()
        try:
            import ntptime
            ntptime.settime()
            self._time_synced = True
            print("NTP UTC:", time.gmtime())
        except (ImportError, OSError) as error:
            print("Time sync fail:", error)
        finally:
            self._resume_sampler_if_measuring()

    # Keep sampling disabled during startup, idle, and network operations.
    def _resume_sampler_if_measuring(self):
        if self._state == "measuring":
            self._sampler.resume()

    # Set the starting times and button state.
    def _init_timing(self):
        self._state = "welcome"
        self._state_since = time.ticks_ms()
        self._last_draw = self._state_since
        self._last_press = self._state_since
        self._previous_button = self._button.value()

    # Load the last three saved HRV measurements
    def _load_history(self):
        entries = []
        try:
            with open(history_filename, "r") as file:
                for line in file:
                    fields = line.strip().split(",")

                    # Skip rows with missing or extra fields
                    if len(fields) != history_field_count:
                        continue
                    try:
                        # Read timestamp, PPI, HR, RMSSD and SDNN
                        entries.append((fields[0], float(fields[1]),
                                        float(fields[2]), float(fields[3]),
                                        float(fields[4])))
                    except ValueError:
                        continue
        except OSError:
            # Handle a missing or unreadable history file
            print("No HRV history file")
        return entries[-history_max_entries:][::-1]  # newest first

    # Save HRV results to file
    def _save_hrv(self):
        hrv = self._monitor.hrv_results

        if hrv is None:
            return

        if self._time_synced:
            date = time.gmtime()
            timestamp = "{}-{}-{} {}:{}:{}".format(
                date[0], date[1], date[2],
                date[3], date[4], date[5]
            )
        else:
            timestamp = "Unknown time"

        try:
            with open(history_filename, "a") as file:
                file.write("{},{:.1f},{:.1f},{:.1f},{:.1f}\n".format(
                    timestamp, hrv[0], hrv[1], hrv[2], hrv[3]
                ))
        except OSError:
            print("HRV save failed")

    # Change the application state and update the OLED display
    def _change_state(self, new_state, now):
        if self._state == "measuring" and new_state != "measuring":
            self._sampler.pause()

        self._state = new_state
        self._state_since = now

        if new_state == "menu":
            self._enter_menu()
        elif new_state == "welcome":
            self._enter_welcome()
        elif new_state == "history":
            self._enter_history()
        elif new_state == "patient_select":
            self._enter_patient_select()
        elif new_state == "kubios_no_wifi":
            self._display.kubios_no_wifi()
        elif new_state == "preparing":
            self._enter_preparing()
        elif new_state == "measuring":
            self._enter_measuring(now)
            self._sampler.resume()
        elif new_state == "results":
            self._enter_results()
        elif new_state == "kubios_waiting":
            self._enter_kubios_waiting(now)
        elif new_state == "kubios_results":
            self._enter_kubios_results()

    # Reset the monitor and show the main menu.
    def _enter_menu(self):
        self._monitor.reset()
        self._rot_previous = self._rot_a.value()
        self._display.menu(self._selected)

    # Show the startup screen.
    def _enter_welcome(self):
        self._display.welcome()

    # Load history and show the newest result.
    def _enter_history(self):
        self._history_entries = self._load_history()
        # Start with the latest measurement
        self._history_index = 0
        self._history_details = False
        # Reset the rotary encoder state
        self._rot_previous = self._rot_a.value()
        self._display.history_list(self._history_entries, self._history_index)

    # Load and show the patient list.
    def _enter_patient_select(self):
        self._patient_id = None
        self._patient_scroll = 0
        self._patient_selected = 0
        self._patient_list_unavailable = False
        self._display.patient_selection([], status="Loading patients")
        self._sampler.pause()
        try:
            self._load_patient_list()
        finally:
            self._resume_sampler_if_measuring()

    # Load patients and show the result or the appropriate connection error.
    def _load_patient_list(self):
        try:
            patients = self._kubios.start_database()
        except (OSError, RuntimeError) as error:
            print("Database setup failed:", error)
            if isinstance(error, RuntimeError) and str(error) == "Wi-Fi timeout":
                self._kubios.disconnect()
                self._change_state("kubios_no_wifi", time.ticks_ms())
            else:
                self._show_patient_database_unavailable()
            return

        if patients is None:
            self._show_patient_database_unavailable()
            return

        self._patients = patients
        self._display.patient_selection(
            self._patients, self._patient_selected,
            self._patient_scroll
        )

    # Show the unavailable state and make the next Kubios attempt reconnect.
    def _show_patient_database_unavailable(self):
        self._kubios.disconnect()
        self._patients = []
        self._patient_list_unavailable = True
        self._display.patient_selection(
            self._patients, self._patient_selected,
            self._patient_scroll, "Database unavailable",
            back_option=True
        )
    # Show the screen before measuring.
    def _enter_preparing(self):
        self._display.preparing()

    # Reset the monitor and show the measurement screen.
    def _enter_measuring(self, now):
        if not self._wlan.isconnected():
            self._wlan.disconnect()
        self._monitor.reset()
        self._last_beat = None
        self._display.measuring(
            None,
            self._selected in (hrv_option, kubios_option),
            self._monitor.ppg_samples if self._selected == hr_option else None
        )
        # Set the last display update time
        self._last_draw = now

    # Save and show HRV results.
    def _enter_results(self):
        if not self._time_synced and self._wlan.isconnected():
            self._sync_clock(time.ticks_ms())
        self._save_hrv()
        self._display.hrv_results(self._monitor.hrv_results)

    # Send hr intervals to Kubios and check for errors.
    def _enter_kubios_waiting(self, now):
        self._kubios_response = None
        self._display.kubios_waiting()

        if self._kubios is None:
            self._kubios_response = {"error": "MQTT unavailable"}
            self._change_state("kubios_results", now)
            return

        try:
            hrv = list(self._monitor.ppi_intervals_ms)
            self._kubios.start_request(hrv)
        except (OSError, RuntimeError) as error:
            print("Kubios request fail:", error)
            self._kubios_response = {"error": str(error)}
            self._change_state("kubios_results", now)

    # Show Kubios results
    def _enter_kubios_results(self):
        self._kubios_page = kubios_heart_rate_page
        self._kubios_displays.results(
            self._kubios_response, self._kubios_page
        )

    # Check if the button is pressed and ignore extra signals.
    def _button_pressed(self, now):
        current = self._button.value()
        pressed = current == 0 and self._previous_button == 1
        self._previous_button = current

        if pressed and time.ticks_diff(now, self._last_press) >= button_debounce_ms:
            self._last_press = now
            return True

        return False

    # Read the rotary encoder.
    def _read_rotation(self):
        current = self._rot_a.value()
        changed = self._rot_previous == 1 and current == 0
        self._rot_previous = current
        if not changed:
            return
        # Check the rotation direction.
        direction = 1 if self._rot_b.value() != current else -1
        if self._state == "history":
            self._rotate_history(direction)

        elif self._state == "kubios_results" and isinstance(self._kubios_response, dict):
            self._rotate_kubios(direction)
        elif self._state == "menu":
            self._rotate_menu(direction)

        elif self._state == "patient_select":
            self._rotate_patients(direction)

    # Scroll through saved measurements.
    def _rotate_history(self, direction):
        if self._history_details:
            return
        self._history_index = max(0, min(
            self._history_index + direction,
            len(self._history_entries)
        ))
        self._display.history_list(
                self._history_entries,
                self._history_index,
            )

    # Scroll through Kubios displays.
    def _rotate_kubios(self, direction):
        self._kubios_page = (self._kubios_page + direction) % kubios_page_count
        self._kubios_displays.results(
            self._kubios_response, self._kubios_page
        )

    # Move between menu options and return to the start or end.
    def _rotate_menu(self, direction):
        self._selected = (self._selected + direction) % (menu_columns * menu_rows)
        self._display.menu(self._selected)

    # Scroll through patients and show the selected patient.
    def _rotate_patients(self, direction):
        option_count = len(self._patients) + 2
        self._patient_selected = (
            self._patient_selected + direction
        ) % option_count

        max_scroll = max(
            0, len(self._patients) - patient_visible_count
        )

        if self._patient_selected < len(self._patients):
            if self._patient_selected < self._patient_scroll:
                self._patient_scroll = self._patient_selected

            elif self._patient_selected >= self._patient_scroll + patient_visible_count:
                self._patient_scroll = (
                    self._patient_selected - patient_visible_count + 1
                )

        self._patient_scroll = max(
            0, min(max_scroll, self._patient_scroll)
        )

        self._display.patient_selection(
            self._patients,
            self._patient_selected,
            self._patient_scroll
        )

    # Choose a patient or add a new one.
    def _select_patient(self, now):
        if self._patient_selected == len(self._patients):
            patient_id = self._add_selected_patient()
        elif self._patient_selected == len(self._patients) + 1:
            self._change_state("menu", now)
            return
        else:
            patient_id = self._selected_patient_id()

        if patient_id is None:
            return
        self._patient_id = patient_id
        self._change_state("preparing", now)

    # Add a new patient and display an error if the database rejects it.
    def _add_selected_patient(self):
        patient_name = self._kubios.next_patient_name(self._patients)
        self._sampler.pause()
        try:
            patient_id = self._kubios.add_patient(patient_name)
        except (OSError, RuntimeError) as error:
            print("Add patient failed:", error)
            patient_id = None
        finally:
            self._resume_sampler_if_measuring()

        if patient_id is None:
            self._kubios.disconnect()
            self._patient_list_unavailable = True
            self._show_patient_selection_error("Patient add failed")
            return None

        print("Created", patient_name, "with ID", patient_id)
        return patient_id

    # Read the selected patient's database ID or show a validation error.
    def _selected_patient_id(self):
        if not 0 <= self._patient_selected < len(self._patients):
            self._show_patient_selection_error("Invalid patient selection")
            return None

        patient = self._patients[self._patient_selected]
        try:
            return int(patient["ID"])
        except (KeyError, TypeError, ValueError):
            print("Selected patient has no valid database ID:", patient)
            self._show_patient_selection_error("Invalid patient ID")
            return None

    # Redraw patient selection with an explanatory status message.
    def _show_patient_selection_error(self, message):
        self._display.patient_selection(
            self._patients, self._patient_selected,
            self._patient_scroll, message,
            back_option=self._patient_list_unavailable
        )

    # Save results to the database and check if it worked.
    def _save_database_measurement(self):
        self._sampler.pause()
        try:
            saved = self._kubios.save_measurement(
                self._monitor.hrv_results, self._patient_id
            )
        except (OSError, RuntimeError) as error:
            print("Database record save failed:", error)
            saved = False
        finally:
            self._resume_sampler_if_measuring()
        self._database_record_status = "saved" if saved else "save failed"

    # Read sensor values from the FIFO and process them while measuring.
    def _read_samples(self):
        while not self._sampler.samples.empty():
            value = self._sampler.samples.get()

            if self._state == "measuring":
                if self._monitor.process(value):
                    self._last_beat = time.ticks_ms()

        dropped = self._sampler.samples.dropped()
        if dropped != self._reported_sample_drops:
            print("ADC samples dropped:", dropped)
            self._reported_sample_drops = dropped

    # Run the main loop.
    def run(self):
        while True:
            self._read_samples()
            now = time.ticks_ms()
            self._maintain_wifi(now)
            pressed = self._button_pressed(now)
            self._handle_state(now, pressed)

    # Run the method for the current state.
    def _handle_state(self, now, pressed):
        if self._state == "welcome":
            self._handle_welcome(now, pressed)
        elif self._state == "menu":
            self._handle_menu(now, pressed)
        elif self._state == "history":
            self._handle_history(now, pressed)
        elif self._state == "patient_select":
            self._handle_patient_select(now, pressed)
        elif self._state == "kubios_no_wifi":
            self._handle_kubios_no_wifi(now, pressed)
        elif self._state == "kubios_waiting":
            self._handle_kubios_waiting(now, pressed)
        elif self._state == "kubios_results":
            self._handle_kubios_results(now, pressed)
        elif self._state == "results":
            self._handle_results(now, pressed)
        elif self._state == "preparing":
            self._handle_preparing(now, pressed)
        elif self._state == "measuring":
            self._handle_measuring(now, pressed)

    # Show the startup animation, then open the menu.
    def _handle_welcome(self, now, pressed):
        elapsed = time.ticks_diff(now, self._state_since)

        progress = min(animation_max_progress, elapsed * animation_max_progress // welcome_ms)

        if time.ticks_diff(now, self._last_draw) >= welcome_update_ms:
            self._display.welcome(progress)
            self._last_draw = now

        if elapsed >= welcome_ms:
            self._change_state("menu", now)

    # Move through the menu and open the selected option.
    def _handle_menu(self, now, pressed):
        self._read_rotation()

        if pressed:
            if self._selected == kubios_option:
                self._change_state("patient_select", now)
            elif self._selected in (hr_option, hrv_option):
                self._change_state("preparing", now)
            elif self._selected == history_option:
                self._change_state("history", now)

    # Scroll through history or return to the menu.
    def _handle_history(self, now, pressed):
        if not pressed:
            self._read_rotation()
            return
        if self._history_details:
            self._history_details = False
            self._display.history_list(
                self._history_entries,
                self._history_index
            )

        elif self._history_index == len(self._history_entries):
            self._change_state("menu", now)

        else:
            self._history_details = True
            self._display.history_result(
                self._history_entries[self._history_index]
            )

    # Scroll through the patient list or choose a patient.
    def _handle_patient_select(self, now, pressed):
        if self._patient_list_unavailable:
            if pressed:
                self._change_state("menu", now)
            return

        if pressed:
            self._select_patient(now)
        else:
            self._read_rotation()

    # Retry Kubios setup after Wi-Fi timeout or return to the menu.
    def _handle_kubios_no_wifi(self, now, pressed):
        if pressed:
            self._change_state("menu", now)
        elif time.ticks_diff(now, self._state_since) >= kubios_wifi_retry_ms:
            self._change_state("patient_select", now)

    # Check for Kubios results, errors or a stop request.
    def _handle_kubios_waiting(self, now, pressed):
        if pressed:
            self._cancel_kubios_waiting(now)
            return
        if self._kubios is not None:
            self._poll_kubios(now)

    # Stop an active Kubios request and return to the menu.
    def _cancel_kubios_waiting(self, now):
        if self._kubios is not None:
            self._kubios.disconnect()
        self._change_state("menu", now)

    # Poll Kubios once and route network errors to the results screen.
    def _poll_kubios(self, now):
        try:
            response = self._kubios.poll()
        except (OSError, RuntimeError) as error:
            print("Kubios poll fail:", error)
            self._show_kubios_error(str(error), now)
            return

        self._handle_kubios_response(response, now)

    # Save successful results or show an error for a terminal response.
    def _handle_kubios_response(self, response, now):
        if isinstance(response, dict):
            self._kubios_response = response
            self._save_database_measurement()
            self._change_state("kubios_results", now)
        elif response == "timeout":
            self._show_kubios_error("No Kubios response", now)
        elif response == "error":
            self._show_kubios_error("Kubios request unavailable", now)
        elif response is not None:
            self._show_kubios_error("Invalid Kubios response", now)

    # Present a Kubios error through the standard results display.
    def _show_kubios_error(self, message, now):
        self._kubios_response = {"error": message}
        self._change_state("kubios_results", now)

    # Scroll through Kubios results or return to the menu.
    def _handle_kubios_results(self, now, pressed):
        if pressed:
            self._change_state("menu", now)
        else:
            self._read_rotation()

    # Return to the menu when the button is pressed.
    def _handle_results(self, now, pressed):
        if pressed:
            self._change_state("menu", now)

    # Wait before starting the measurement.
    def _handle_preparing(self, now, pressed):
        if time.ticks_diff(now, self._state_since) >= preparing_ms:
            self._change_state("measuring", now)

    # Update the screen and check if HRV measurement is finished.
    def _handle_measuring(self, now, pressed):
        if pressed:
            self._change_state("menu", now)
        else:
            self._monitor.check_timeout()

            if self._selected in (hrv_option, kubios_option) and self._monitor.hrv_done:
                if self._selected == kubios_option:
                    self._change_state("kubios_waiting", now)
                else:
                    self._change_state("results", now)

            elif time.ticks_diff(now, self._last_draw) >= display_update_ms:
                beat = self._last_beat is not None and time.ticks_diff(now, self._last_beat) < heart_pulse_ms

                self._display.measuring(
                    self._monitor.bpm,
                    self._selected in (hrv_option, kubios_option),
                    self._monitor.ppg_samples if self._selected == hr_option else None,
                    beat,
                    self._monitor.hrv_seconds_left()
                )
                self._last_draw = now

PulseApp().run()
