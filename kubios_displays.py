import framebuf
import math
import settings
from age_faces import age_faces
from stress_faces import stress_faces


class KubiosDisplays:
    # Render Kubios analysis results on the OLED display.

    def __init__(self, display):
        self._oled = display._oled

    # Draw the requested Kubios results page and its page indicator.
    def results(self, response, page=settings.kubios_heart_rate_page):
        values = self._find_values(response)
        self._oled.fill(settings.oled_color_off)
        self._render_page(values, page)
        self._draw_page_dots(page)
        self._oled.show()

    # Formatted analysis values to the renderer for the selected page.
    def _render_page(self, values, page):
        if page == settings.kubios_heart_rate_page:
            self._heart_rate_page(values)
        elif page == settings.kubios_stress_page:
            self._stress_page(values["stress_level"])
        elif page == settings.kubios_nervous_system_page:
            self._nervous_system_page(values)
        elif page == settings.kubios_physiological_age_page:
            self._physiological_age_page(values)

    # Draw SNS and PNS values and their signed index bars.
    def _nervous_system_page(self, values):
        self._centered_text("Nervous System", settings.kubios_nervous_title_y)
        self._draw_index("SNS", values["sns"], settings.kubios_sns_y)
        self._draw_index("PNS", values["pns"], settings.kubios_pns_y)

    # Draw the physiological age label, face and value.
    def _physiological_age_page(self, values):
        self._centered_text("Physiological", settings.kubios_age_title_y)
        self._centered_text("Age", settings.kubios_age_subtitle_y)
        value = values["physiological_age"]
        age_level = self._age_face_level(value)
        if age_level is not None:
            self._draw_face(
                age_faces[age_level], settings.kubios_age_face_width,
                settings.kubios_age_face_height, settings.kubios_age_face_x,
                settings.kubios_age_face_y
            )
        self._oled.text(
            value, settings.kubios_age_value_x, settings.kubios_age_value_y,
            settings.oled_color_on
        )
        self._oled.text(
            "years", settings.kubios_age_value_x,
            settings.kubios_age_unit_y, settings.oled_color_on
        )

    # Draw heart rate and mean RR interval values.
    def _heart_rate_page(self, values):
        self._centered_text("HEART RATE", settings.kubios_heart_title_y)
        self._draw_heart_bitmap()
        self._oled.text(
            values["mean_hr_bpm"], settings.kubios_heart_rate_value_x,
            settings.kubios_heart_rate_value_y, settings.oled_color_on
        )
        self._oled.text(
            "BPM", settings.kubios_heart_rate_label_x,
            settings.kubios_heart_rate_label_y, settings.oled_color_on
        )
        self._oled.text(
            "RR: " + values["mean_rr_ms"] + " ms",
            settings.kubios_mean_rr_x, settings.kubios_mean_rr_y,
            settings.oled_color_on
        )

    # Draw the configured heart bitmap at the requested display position.
    def _draw_heart_bitmap(self):
        size = settings.kubios_heart_pixel_size
        for row, pattern in enumerate(settings.heart_pattern):
            for column, pixel in enumerate(pattern):
                if pixel == "1":
                    self._oled.fill_rect(
                        settings.kubios_heart_x + column * size,
                        settings.kubios_heart_y + row * size,
                        size, size, settings.oled_color_on
                    )

    # Draw the stress value, its matching face and a description.
    def _stress_page(self, value):
        self._centered_text("Stress Level", settings.kubios_stress_title_y)
        stress_level = self._stress_face_level(value)
        if stress_level is not None:
            self._draw_face(
                stress_faces[stress_level], settings.kubios_stress_face_width,
                settings.kubios_stress_face_height, settings.kubios_stress_face_x,
                settings.kubios_stress_face_y
            )
        self._oled.text(
            value, settings.kubios_stress_value_x,
            settings.kubios_stress_value_y, settings.oled_color_on
        )
        self._centered_text(
            self._stress_description(stress_level) if stress_level else "No data",
            settings.kubios_stress_description_y
        )

    # Draw text centered horizontally
    def _centered_text(self, text, y):
        x = max(
            0, (settings.oled_width - len(text) * settings.font_width) // 2
        )
        self._oled.text(text, x, y, settings.oled_color_on)

    # Draw page indicators and mark the currently selected page.
    def _draw_page_dots(self, selected):
        cell_width = settings.kubios_dot_cell_width
        total_width = cell_width * settings.kubios_page_count
        start_x = (settings.oled_width - total_width) // 2
        y = settings.oled_height - settings.kubios_dot_y_offset
        selected_size = settings.kubios_dot_selected_size
        unselected_size = settings.kubios_dot_unselected_size
        for index in range(settings.kubios_page_count):
            x = start_x + index * cell_width
            if index == selected:
                offset = (cell_width - selected_size) // 2
                self._oled.fill_rect(
                    x + offset, y, selected_size, selected_size,
                    settings.oled_color_on
                )
            else:
                offset = (cell_width - unselected_size) // 2
                self._oled.rect(
                    x + offset, y + offset, unselected_size,
                    unselected_size, settings.oled_color_on
                )

    # Scale a face bitmap and draw it at the requested display position.
    def _draw_face(self, bitmap, width,
                   height, x, y):
        face = framebuf.FrameBuffer(
            bytearray(bitmap), settings.face_width, settings.face_height,
            framebuf.MONO_VLSB
        )
        for target_y in range(height):
            source_y = target_y * settings.face_height // height
            for target_x in range(width):
                source_x = target_x * settings.face_width // width
                if face.pixel(source_x, source_y):
                    self._oled.pixel(
                        x + target_x, y + target_y, settings.oled_color_on
                    )

    # Draw a nervous system index label, value and signed bar.
    def _draw_index(self, label, value, y):
        numeric_value = self._numeric_value(value)
        value_x = max(
            settings.kubios_index_value_min_x,
            settings.oled_width - len(value) * settings.font_width
        )
        self._oled.text(
            label, settings.kubios_index_label_x, y, settings.oled_color_on
        )
        self._oled.text(value, value_x, y, settings.oled_color_on)
        self._draw_index_bar(numeric_value, y)

    # Draw an index bar and fill it in the value's positive or negative direction.
    def _draw_index_bar(self, numeric_value, y):
        bar_x = settings.kubios_index_bar_x
        bar_y = y + settings.kubios_index_bar_y_offset
        bar_width = settings.oled_width - settings.kubios_index_bar_x_margin
        bar_height = settings.kubios_index_bar_height
        center = bar_x + bar_width // 2
        self._oled.rect(
            bar_x, bar_y, bar_width, bar_height, settings.oled_color_on
        )
        self._oled.vline(
            center, bar_y, bar_height, settings.oled_color_on
        )
        if numeric_value is None:
            return

        # Clamp the signed index to the available half-bar width.
        half_width = bar_width // 2 - settings.kubios_index_bar_x
        extent = min(
            half_width,
            int(abs(numeric_value) * half_width / settings.kubios_index_bar_scale)
        )
        fill_y = bar_y + settings.kubios_index_bar_fill_y_offset
        fill_x = center if numeric_value >= 0 else center - extent
        self._oled.fill_rect(
            fill_x, fill_y, extent, settings.kubios_index_bar_fill_height,
            settings.oled_color_on
        )

    # Convert a display value to a finite float when possible.
    def _numeric_value(self, value):
        try:
            number = float(value)
        except (OverflowError, TypeError, ValueError):
            return None
        return number if math.isfinite(number) else None

    # Map a stress index to a bounded stress-face level.
    def _stress_face_level(self, value):
        numeric_value = self._numeric_value(value)
        if numeric_value is None:
            return None
        return max(
            settings.kubios_stress_level_min,
            min(
                settings.kubios_stress_level_max,
                int(numeric_value) // settings.kubios_stress_level_step
                or settings.kubios_stress_level_min
            )
        )

    # Return the configured description for a stress-face level.
    def _stress_description(self, level):
        index = level - settings.kubios_stress_level_min
        return settings.kubios_stress_descriptions[index]

    # Map physiological age to a bounded age-face level.
    def _age_face_level(self, value):
        numeric_value = self._numeric_value(value)
        if numeric_value is None:
            return None
        return max(
            settings.kubios_age_level_min,
            min(
                settings.kubios_age_level_max,
                int(numeric_value) // settings.kubios_age_level_step
            )
        )

    # Extract and format the analysis values displayed across Kubios pages.
    def _find_values(self, response):
        data = response.get("data", {}) if isinstance(response, dict) else {}
        analysis = data.get("analysis", {}) if isinstance(data, dict) else {}
        if not isinstance(analysis, dict):
            analysis = {}

        return {
            "mean_rr_ms": self._format_value(analysis.get("mean_rr_ms")),
            "stress_level": self._format_value(analysis.get("stress_index")),
            "mean_hr_bpm": self._format_value(analysis.get("mean_hr_bpm")),
            "rmssd": self._format_value(analysis.get("rmssd_ms")),
            "sns": self._format_value(analysis.get("sns_index")),
            "pns": self._format_value(analysis.get("pns_index")),
            "physiological_age": self._format_value(
                analysis.get("physiological_age")
            )
        }

    # Format one analysis value for the fixed-width OLED display.
    def _format_value(self, value):
        if value is None or isinstance(value, (dict, list)):
            return "--"
        if isinstance(value, float):
            if not math.isfinite(value):
                return "--"
            return str(round(value, settings.kubios_decimal_places))
        return str(value)[:settings.kubios_value_length]
