from machine import Pin, I2C
from ssd1306 import SSD1306_I2C
from settings import (
    oled_scl_pin, oled_sda_pin, oled_width, oled_height,
    i2c_frequency, ppg_graph_top, oled_i2c_bus,
    font_width, font_height, bits_per_byte, text_line_height,
    history_list_top, history_row_height,
    history_result_step, history_footer_y,
    menu_columns, menu_rows, menu_cell_gap, menu_text_y,
    menu_heart_text_y, menu_rate_text_y, patient_visible_count,
    patient_list_top, patient_row_height, patient_text_padding,
    ADD_patient_y, ADD_patient_height, project_name,
    animation_max_progress, rotation_end, text_move_end,
    initial_zoom, zoom_power, full_rotation, rotation_available_height,
    title_start_y, title_bottom_y, heart_center_y, heart_pixel_size,
    heart_beat_count, heart_pulse_power, heart_pattern,
    live_heart_normal_size, live_heart_beat_size,
    live_heart_normal_offset, live_heart_beat_offset,
    live_BPM_x, live_header_y
)

import math
import framebuf
import time


class PulseDisplay:
    # Set up the OLED display.
    def __init__(self):
        self._init_oled()

    def _init_oled(self):
        i2c = I2C(oled_i2c_bus, scl=Pin(oled_scl_pin), sda=Pin(oled_sda_pin),
                  freq=i2c_frequency)
        self._oled = SSD1306_I2C(oled_width, oled_height, i2c)

    # Keep display bus errors from stopping sensor processing.
    def _show(self):
        try:
            self._oled.show()
        except OSError as error:
            print("OLED update failed:", error)
            try:
                self._init_oled()
            except OSError as recovery_error:
                print("OLED reconnect failed:", recovery_error)

    # Show text on the display.
    def _show_lines(self, lines):
        self._oled.fill(0)
        for index, line in enumerate(lines):
            self._oled.text(line, 0, index * text_line_height, 1)
        self._show()

    # Draw a heart icon.
    def _draw_heart(self, start_x, start_y, size):
        for y in range(len(heart_pattern)):
            for x in range(len(heart_pattern[y])):
                if heart_pattern[y][x] == "1":
                    self._oled.fill_rect(
                        start_x + x * size,
                        start_y + y * size,
                        size, size, 1
                    )

    # Show the startup animation.
    def welcome(self, progress=0):
        self._oled.fill(0)
        progress = max(0, min(animation_max_progress, progress))
        if progress < rotation_end:
            self._draw_rotating_title(progress)
        elif progress < text_move_end:
            self._move_title_down(progress)
        else:
            self._draw_title(title_bottom_y)
            self._draw_startup_heart(progress)
        self._show()

    # Draw the project name.
    def _draw_title(self, y):
        x = (oled_width - len(project_name) * font_width) // 2
        self._oled.text(project_name, x, y, 1)

    # Rotate and resize the project name.
    def _draw_rotating_title(self, progress):
        rotation_progress = progress / rotation_end
        angle = rotation_progress * full_rotation
        text_width = len(project_name) * font_width
        zoom = initial_zoom + (1 - initial_zoom) * rotation_progress ** zoom_power
        max_scale = rotation_available_height / (
            abs(math.sin(angle)) * text_width + font_height
        )
        scale = min(zoom, max_scale)
        buffer = bytearray((text_width + bits_per_byte - 1) // bits_per_byte * font_height)
        fb = framebuf.FrameBuffer(buffer, text_width, font_height, framebuf.MONO_HLSB)
        fb.text(project_name, 0, 0, 1)
        self._rotate_pixels(fb, text_width, angle, scale)

    # Rotate the text pixels.
    def _rotate_pixels(self, fb, text_width, angle, scale):
        cos_angle = math.cos(angle)
        sin_angle = math.sin(angle)
        for x in range(text_width):
            for y in range(font_height):
                if fb.pixel(x, y):
                    dx = (x - text_width // 2) * scale
                    dy = (y - font_height // 2) * scale
                    new_x = int(oled_width // 2 + dx * cos_angle - dy * sin_angle)
                    new_y = int(oled_height // 2 + dx * sin_angle + dy * cos_angle)
                    if 0 <= new_x < oled_width and 0 <= new_y < oled_height:
                        self._oled.pixel(new_x, new_y, 1)

    # Move the project name down.
    def _move_title_down(self, progress):
        y = title_start_y + (progress - rotation_end) * (
            title_bottom_y - title_start_y
        ) // (text_move_end - rotation_end)
        self._draw_title(y)

    # Draw a beating heart.
    def _draw_startup_heart(self, progress):
        beat_progress = (progress - text_move_end) / (
            animation_max_progress - text_move_end
        )
        pulse = math.sin(beat_progress * heart_beat_count * math.pi) ** heart_pulse_power
        size = round(heart_pixel_size + pulse)
        start_x = (oled_width - len(heart_pattern[0]) * size) // 2
        start_y = heart_center_y - len(heart_pattern) * size // 2
        self._draw_heart(start_x, start_y, size)

    # Show the main menu.
    def menu(self, selected=0):
        self._oled.fill(0)
        cell_width = oled_width // menu_columns
        cell_height = oled_height // menu_rows
        items = ("Heart Rate", "HRV", "Kubios", "History")
        for i, name in enumerate(items):
            x = (i % menu_columns) * cell_width
            y = (i // menu_columns) * cell_height
            color = self._draw_menu_cell(x, y, cell_width, cell_height, i == selected)
            self._draw_menu_text(name, x, y, cell_width, color)
        self._show()

    # Draw a menu cell.
    def _draw_menu_cell(self, x, y, width, height, selected):
        if selected:
            self._oled.fill_rect(x, y, width - menu_cell_gap, height - menu_cell_gap, 1)
            return 0
        self._oled.rect(x, y, width - menu_cell_gap, height - menu_cell_gap, 1)
        return 1

    # Draw the menu text.
    def _draw_menu_text(self, name, x, y, cell_width, color):
        if name == "Heart Rate":
            self._oled.text("Heart", x + (cell_width - len("Heart") * font_width) // 2, y + menu_heart_text_y, color)
            self._oled.text("Rate", x + (cell_width - len("Rate") * font_width) // 2, y + menu_rate_text_y, color)
        else:
            text_x = x + (cell_width - len(name) * font_width) // 2
            self._oled.text(name, text_x, y + menu_text_y, color)

    # Show the patient list.
    def patient_selection(self, patients, selected=0, scroll=0, status=None,
                          back_option=False):
        patients = patients or []
        max_scroll = max(0, len(patients) - patient_visible_count)
        scroll = max(0, min(scroll, max_scroll))
        self._oled.fill(0)
        if status == "Database unavailable":
            self._oled.text("Database", 0, 0, 1)
            self._oled.text("unavailable", 0, font_height + 1, 1)
        else:
            title = "Choose patient" if status is None else str(status)[:oled_width // font_width]
            self._oled.text(title, 0, 0, 1)
        self._draw_patient_list(patients, selected, scroll)
        if back_option:
            self._draw_patient_back()
        else:
            self._draw_add_patient(selected == len(patients))
        self._show()

    # Draw the visible patients.
    def _draw_patient_list(self, patients, selected, scroll):
        for row in range(patient_visible_count):
            patient_index = scroll + row
            if patient_index >= len(patients):
                break
            self._draw_patient_row(patients[patient_index], row, patient_index == selected)

    # Draw one patient row.
    def _draw_patient_row(self, patient, row, selected):
        patient_id = str(patient.get("ID", "?"))
        name = str(patient.get("Name", "Unknown"))
        line = "{}:{}".format(patient_id, name)[:oled_width // font_width]
        y = patient_list_top + row * patient_row_height
        if selected:
            self._oled.fill_rect(0, y, oled_width, patient_row_height, 1)
            self._oled.text(line, 0, y + patient_text_padding, 0)
        else:
            self._oled.text(line, 0, y + patient_text_padding, 1)

    # Draw the add patient option.
    def _draw_add_patient(self, selected):
        if selected:
            self._oled.fill_rect(0, ADD_patient_y, oled_width, ADD_patient_height, 1)
            self._oled.text("+ Add patient", 0, ADD_patient_y + patient_text_padding, 0)
        else:
            self._oled.text("+ Add patient", 0, ADD_patient_y + patient_text_padding, 1)

    # Patients screen back in case of database fail
    def _draw_patient_back(self):
        self._oled.fill_rect(0, ADD_patient_y, oled_width, ADD_patient_height, 1)
        self._oled.text("Press to BACK", 0, ADD_patient_y + patient_text_padding, 0)

    # Show HRV results.
    def hrv_results(self, results):
        if results is None:
            self._show_lines(["Basic HRV", "", "No valid data", "Press to BACK"])
            return
        mean_ppi, mean_hr, rmssd, sdnn = results
        self._show_lines([
            "Basic HRV",
            "PPI: " + str(round(mean_ppi)) + " ms",
            "HR: " + str(round(mean_hr)) + " bpm",
            "RMSSD: " + str(round(rmssd)) + " ms",
            "SDNN: " + str(round(sdnn)) + " ms"
        ])

    # Show the Kubios waiting screen.
    def kubios_waiting(self):
        self._show_lines([
            "Kubios",
            "",
            "Waiting for",
            "analysis...",
            "Press to BACK"
        ])

    def kubios_no_wifi(self):
        self._show_lines([
            "Kubios",
            "",
            "No Wi-Fi",
            "Wait 3s to retry",
            "Press to BACK"
        ])

    # Show the list of saved HRV measurements.
    def history_list(self, entries, selected=0):
        self._oled.fill(0)
        self._oled.text("HRV History UTC", 0, 0, 1)

        if not entries:
            self._oled.text("No saved HRV", 0, history_list_top, 1)

        for index, entry in enumerate(entries):
            self._draw_history_row(
                self._history_timestamp(entry[0]), index, selected
            )

        back_row = len(entries) if entries else 1
        self._draw_history_row(
            "Back", back_row,
            back_row if selected == len(entries) else -1
        )
        self._show()

    # Format the timestamp to fit the OLED display.
    def _history_timestamp(self, timestamp):
        try:
            date, clock = timestamp.split()
            year, month, day = [int(value) for value in date.split("-")]
            hour, minute, second = [int(value) for value in clock.split(":")]
            return "{:02d}.{:02d}.{:02d} {:02d}:{:02d}".format(
                day, month, year % 100, hour, minute
            )
        except (ValueError, TypeError):
            return "No time data"

    # Highlight the selected history menu row.
    def _draw_history_row(self, text, index, selected):
        y = history_list_top + index * history_row_height
        color = 1
        if index == selected:
            self._oled.fill_rect(
                0, y, oled_width, history_row_height - 1, 1
            )
            color = 0
        self._oled.text(text, 4, y + 1, color)

    # Show all four HRV values for the selected measurement.
    def history_result(self, entry):
        _, ppi, hr, rmssd, sdnn = entry
        lines = [
            "HRV Results",
            "PPI: {} ms".format(round(ppi)),
            "HR: {} bpm".format(round(hr)),
            "RMSSD: {} ms".format(round(rmssd)),
            "SDNN: {} ms".format(round(sdnn))
        ]
        self._oled.fill(0)
        for index, line in enumerate(lines):
            self._oled.text(line, 0, index * history_result_step, 1)
        self._oled.text("Press to BACK", 0, history_footer_y, 1)
        self._show()

    # Show the preparation screen.
    def preparing(self):
        self._show_lines([
            "HR monitor",
            "",
            "Preparing...",
            "Keep finger still"
        ])

    # Show the current measurement.
    def measuring(self, bpm, hrv=False, ppg_samples=None, beat=False, remaining=None):
        value = "--" if bpm is None else str(bpm)
        if ppg_samples is not None:
            self._draw_live_hr(value, ppg_samples, beat)
        else:
            self._draw_measurement_screen(value, hrv, remaining)

    # Show heart rate and the HR graph.
    def _draw_live_hr(self, value, ppg_samples, beat):
        self._oled.fill(0)
        if beat:
            self._draw_heart(live_heart_beat_offset, live_heart_beat_offset, live_heart_beat_size)
        else:
            self._draw_heart(live_heart_normal_offset, live_heart_normal_offset, live_heart_normal_size)
        self._oled.text(value, live_BPM_x, live_header_y, 1)
        self._oled.text("STOP", oled_width - len("STOP") * font_width, live_header_y, 1)
        self._draw_ppg_graph(ppg_samples)
        self._show()

    # Draw the HR signal.
    def _draw_ppg_graph(self, ppg_samples):
        if len(ppg_samples) <= 1:
            return
        minimum = min(ppg_samples)
        amplitude = max(max(ppg_samples) - minimum, 1)
        graph_height = oled_height - ppg_graph_top - 1
        last_y = oled_height - 1 - (ppg_samples[0] - minimum) * graph_height // amplitude
        for x in range(1, len(ppg_samples)):
            y = oled_height - 1 - (ppg_samples[x] - minimum) * graph_height // amplitude
            self._oled.line(x - 1, last_y, x, y, 1)
            last_y = y

    # Show the measurement and time left.
    def _draw_measurement_screen(self, value, hrv, remaining):
        title = "Measuring HRV" if hrv else "Measuring HR"
        time_left = ""
        if hrv:
            if remaining is None:
                time_left = "Waiting pulse"
            else:
                time_left = "Time left: " + str(remaining) + "s"
        self._show_lines([
            title,
            "",
            "BPM: " + value,
            time_left,
            "Press to STOP"
        ])
