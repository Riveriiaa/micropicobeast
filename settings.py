import math

# Hardware pins
adc_pin = 26
led_pin = 22
button_pin = 12
oled_scl_pin = 15
oled_sda_pin = 14
rot_a_pin = 10
rot_b_pin = 11

# OLED settings
oled_width = 128
oled_height = 64
oled_color_off = 0
oled_color_on = 1
i2c_frequency = 400_000
ppg_graph_top = 16

# Sampling settings
sample_rate = 250
fifo_size = 512

# Timing settings
welcome_ms = 3500
preparing_ms = 2000
display_update_ms = 50
button_debounce_ms = 180

# Heart rate settings
min_bpm = 40
max_bpm = 200
no_beat_timeout_ms = 3000

# HRV settings
hrv_duration_seconds = 30


# Wi-Fi settings
wifi_timeout_ms = 10000
wifi_check_ms = 1000
wifi_retry_ms = 10000
ntp_retry_ms = 60000
kubios_wifi_retry_ms = 3000


# Kubios/database request/response topics
REQUEST_TOPIC = b"kubios/request"
RESPONSE_TOPIC = b"kubios/response"
DATABASE_ADD_DEVICE_TOPIC = b"database/devices/add"
DATABASE_ADD_PATIENT_TOPIC = b"database/patients/add"
DATABASE_LIST_PATIENTS_TOPIC = b"database/patients/list"
DATABASE_ADD_RECORD_TOPIC = b"database/records/add"
DATABASE_RESPONSE_TOPIC = b"database/response"
DEVICE_NAME = "MicroPicoBeast"
OUTPUT_FILE = "mqtt_response.json"
TIMEOUT_MS = 60000
DATABASE_TIMEOUT_MS = 10000
mqtt_poll_interval_ms = 100

# Kubios screen layout
oled_i2c_bus = 1
font_width = 8
font_height = 8
bits_per_byte = 8
text_line_height = 12
visible_detail_lines = 4
kubios_value_length = 12
kubios_decimal_places = 1
kubios_page_count = 4
kubios_heart_rate_page = 0
kubios_stress_page = 1
kubios_nervous_system_page = 2
kubios_physiological_age_page = 3
kubios_stress_level_step = 10
kubios_stress_level_min = 1
kubios_stress_level_max = 10
kubios_stress_descriptions = (
    "Extremely Low", "Very Low", "Low", "Moderate Low", "Moderate",
    "Moderate High", "High", "Very High", "Extremely High", "Severe"
)
kubios_age_level_step = 10
kubios_age_level_min = 1
kubios_age_level_max = 9
kubios_heart_title_y = 0
kubios_heart_x = 8
kubios_heart_y = 13
kubios_heart_pixel_size = 4
kubios_heart_rate_value_x = 72
kubios_heart_rate_value_y = 17
kubios_heart_rate_label_x = 80
kubios_heart_rate_label_y = 27
kubios_mean_rr_x = 4
kubios_mean_rr_y = 47
kubios_stress_title_y = 0
kubios_stress_face_x = 16
kubios_stress_face_y = 11
kubios_stress_face_width = 28
kubios_stress_face_height = 28
kubios_stress_value_x = 49
kubios_stress_value_y = 27
kubios_stress_description_y = 47
kubios_nervous_title_y = 0
kubios_sns_y = 14
kubios_pns_y = 37
kubios_index_label_x = 0
kubios_index_value_min_x = 32
kubios_index_bar_x = 8
kubios_index_bar_x_margin = 16
kubios_index_bar_y_offset = 9
kubios_index_bar_height = 7
kubios_index_bar_fill_y_offset = 2
kubios_index_bar_fill_height = 3
kubios_index_bar_scale = 5
kubios_age_title_y = 0
kubios_age_subtitle_y = 9
kubios_age_face_x = 12
kubios_age_face_y = 19
kubios_age_face_width = 32
kubios_age_face_height = 32
kubios_age_value_x = 51
kubios_age_value_y = 29
kubios_age_unit_y = 39
kubios_dot_cell_width = 12
kubios_dot_y_offset = 5
kubios_dot_selected_size = 5
kubios_dot_unselected_size = 3
face_width = 48
face_height = 48

# Main menu
menu_columns = 2
menu_rows = 2
menu_cell_gap = 1
menu_text_y = 12
menu_heart_text_y = 7
menu_rate_text_y = 17


# Patient selection
patient_visible_count = 4
patient_list_top = 11
patient_row_height = 10
patient_text_padding = 1
ADD_patient_y = 52
ADD_patient_height = 11


# Startup animation
project_name = "MicroPicoBeast"
animation_max_progress = 100
rotation_end = 50
text_move_end = 65
initial_zoom = 0.02
zoom_power = 2
full_rotation = 2 * math.pi
rotation_available_height = 54
title_start_y = 28
title_bottom_y = 52
heart_center_y = 25
heart_pixel_size = 4
heart_beat_count = 2
heart_pulse_power = 6


# Heart pattern shared by startup and measurement
heart_pattern = (
    "01100110",
    "11111111",
    "11111111",
    "11111111",
    "01111110",
    "00111100",
    "00011000",
    "00000000"
)

# Live heart rate display
live_heart_normal_size = 1
live_heart_beat_size = 2
live_heart_normal_offset = 4
live_heart_beat_offset = 0
live_BPM_x = 24
live_header_y = 4


#main.py
# Menu settings
hr_option = 0
hrv_option = 1
kubios_option = 2
history_option = 3

# Animation timing
heart_pulse_ms = 150
welcome_update_ms = 30

# History settings
history_filename = "hrv_history.csv"
history_max_entries = 3
history_field_count = 5
history_list_top = 11
history_row_height = 12
history_result_step = 10
history_footer_y = 55

#pulse.py
# Pulse signal processing
calibration_samples = 500
min_amplitude = 300
interval_history = 3
filter_window = 5
reset_ratio = 0.25
interval_tolerance = 0.15

# LED settings
led_brightness = 2000
led_frequency = 1000

# Time conversion
milliseconds_per_second = 1000
seconds_per_minute = 60

# HRV calculation
min_hrv_intervals = 2

# PPG graph settings
ppg_sample_step = 5
