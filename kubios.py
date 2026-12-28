import json
import math
import time
import network
import ubinascii
from umqtt.simple import MQTTClient
import settings
import wlan_settings

class Kubios:
    # Manage network requests and patient measurement records
    _PATIENT_PREFIX = "Patient"
    _ANALYSIS_METRIC_FIELDS = (
        ("sns", "sns_index"),
        ("pns", "pns_index"),
        ("physiological_age", "physiological_age"),
        ("stress_index", "stress_index")
    )
    _MEASUREMENT_METRIC_FIELDS = (
        "sns", "pns", "physiological_age", "stress_index"
    )

    # Initialize MQTT, response and device registration state.
    def __init__(self):
        self.latest_response = None
        self.latest_database_response = None
        self._client = None
        self.real_mac = None
        self._waiting_since = None
        self._subscriptions = []
        self._kubios_request_active = False
        self._device_ready = False

    # Store valid MQTT responses addressed to this device.
    def mqtt_callback(self, topic, msg):
        try:
            response = json.loads(msg.decode())
        except (ValueError, TypeError):
            print("Invalid MQTT JSON response on", topic)
            return

        if not isinstance(response, dict) or response.get("mac") != self.real_mac:
            return

        if topic == settings.RESPONSE_TOPIC:
            self.latest_response = response
        elif topic == settings.DATABASE_RESPONSE_TOPIC:
            self.latest_database_response = response

    # Connect to the configured Wi-Fi network or raise on timeout.
    def connect_wifi(self):
        wlan = network.WLAN(network.STA_IF)
        wlan.active(True)

        if not wlan.isconnected():
            print("Connecting to Wi-Fi...")
            wlan.connect(wlan_settings.SSID, wlan_settings.PASSWORD)
            started = time.ticks_ms()
            while not wlan.isconnected():
                if time.ticks_diff(
                    time.ticks_ms(), started
                ) >= settings.wifi_timeout_ms:
                    wlan.disconnect()
                    raise RuntimeError("Wi-Fi timeout")
                time.sleep_ms(settings.wifi_check_ms)

        print("Wi-Fi connected:", wlan.ifconfig()[0])
        return wlan

    # Return the WLAN interface MAC address as uppercase hexadecimal.
    def get_pico_mac(self, wlan):
        return ubinascii.hexlify(wlan.config("mac")).decode().upper()

    # Create and connect the mqtt client once, then subscribe to database replies.
    def _ensure_mqtt(self):
        if self._client is not None:
            return

        self.real_mac = self.get_pico_mac(self.connect_wifi())

        self._client = MQTTClient(
            client_id=self.real_mac,
            server=wlan_settings.BROKER_IP,
            port=wlan_settings.PORT
        )
        self._client.set_callback(self.mqtt_callback)
        self._client.connect()
        self._subscribe(settings.DATABASE_RESPONSE_TOPIC)
        print("MQTT connected:", wlan_settings.BROKER_IP, wlan_settings.PORT)

    # Subscribe to a topic only once per MQTT connection.
    def _subscribe(self, topic):
        if topic not in self._subscriptions:
            self._client.subscribe(topic)
            self._subscriptions.append(topic)

    # Publish a database request and wait for its response or the configured timeout.
    def _database_request(self, topic,
                          payload):
        try:
            self._ensure_mqtt()
            self.latest_database_response = None
            message = json.dumps(payload).encode()
            print("Publishing to", topic, ":", message)
            self._client.publish(topic, message)

            started = time.ticks_ms()
            while time.ticks_diff(
                time.ticks_ms(), started
            ) < settings.DATABASE_TIMEOUT_MS:
                self._client.check_msg()
                if self.latest_database_response is not None:
                    print("Database response:", self.latest_database_response)
                    return self.latest_database_response
                time.sleep_ms(settings.mqtt_poll_interval_ms)
        except (OSError, RuntimeError):
            self.disconnect()
            raise

        print("Timed out waiting for database response.")
        self.disconnect()
        return None

    # Register this HR device in the database if device is not yet registered.
    def ensure_device_registered(self):
        if self._device_ready:
            return True

        response = self._database_request(settings.DATABASE_ADD_DEVICE_TOPIC, {
            "mac": self.real_mac,
            "device_name": settings.DEVICE_NAME
        })
        if response is not None and response.get("message") == "OK":
            print("Device registration confirmed.")
            self._device_ready = True
            return True

        print("Device add was not confirmed; checking existing registration.")
        return False

    # Retrieve and validate the patient list from the database associated with this device.
    def load_patients(self):
        response = self._database_request(
            settings.DATABASE_LIST_PATIENTS_TOPIC,
            {"mac": self.real_mac}
        )
        if response is None or response.get("message") != "OK":
            print("Unable to retrieve patients.")
            return None

        patients = response.get("data")
        if not isinstance(patients, list):
            print("Invalid patient list in database response.")
            return None
        return patients

    # Connect to the database, register the device if needed, and load patients.
    def start_database(self):
        wlan = self.connect_wifi()
        self.real_mac = self.get_pico_mac(wlan)
        print("Device MAC:", self.real_mac)
        self._ensure_mqtt()

        if not self.ensure_device_registered():
            patients = self.load_patients()
            if patients is None:
                print("Device is not registered or database is unavailable.")
                return None
            print("Patient list confirms this device is already registered.")
            self._device_ready = True
            return patients

        return self.load_patients()

    # Extract the numeric suffix from a generated Patient name when valid.
    def _patient_number(self, patient):
        if not isinstance(patient, dict):
            return 0
        name = patient.get("Name", "")
        if not isinstance(name, str) or not name.startswith(self._PATIENT_PREFIX):
            return 0
        suffix = name[len(self._PATIENT_PREFIX):]
        if not suffix.isdigit():
            return 0
        try:
            return int(suffix)
        except ValueError:
            return 0

    # Generate a patient name whose number follows the highest existing number.
    def next_patient_name(self, patients):
        highest_number = 0
        for patient in patients:
            highest_number = max(
                highest_number, self._patient_number(patient)
            )
        return "{}{}".format(self._PATIENT_PREFIX, highest_number + 1)

    # Add a patient to the database and return its ID.
    def add_patient(self, name):
        response = self._database_request(settings.DATABASE_ADD_PATIENT_TOPIC, {
            "mac": self.real_mac,
            "patient_name": name
        })
        if response is None or response.get("message") != "OK":
            print("Unable to add patient.")
            return None

        try:
            return int(response.get("data"))
        except (TypeError, ValueError):
            print("Add-patient response did not contain a valid patient ID.")
            return None

    # Select valid readiness metrics from a Kubios response.
    def _extract_analysis_metrics(self, response):
        # Kubios readiness results are contained in data.analysis.
        analysis = self._analysis_values(response)
        metrics = {}
        for field, response_key in self._ANALYSIS_METRIC_FIELDS:
            value = self._numeric_metric(analysis.get(response_key))
            if value is not None:
                metrics[field] = value
        return metrics

    # Return the analysis object when the response has the expected structure.
    @staticmethod
    def _analysis_values(response):
        if not isinstance(response, dict):
            return {}
        data = response.get("data")
        if not isinstance(data, dict):
            return {}
        analysis = data.get("analysis")
        return analysis if isinstance(analysis, dict) else {}

    # Convert supported numeric values and reject booleans and infinite values.
    @staticmethod
    def _numeric_metric(value):
        if isinstance(value, bool):
            return None
        if isinstance(value, (int, float)):
            try:
                return value if math.isfinite(value) else None
            except OverflowError:
                return None
        if isinstance(value, str):
            try:
                number = float(value)
                return number if math.isfinite(number) else None
            except (OverflowError, ValueError):
                return None
        return None

    # Validate HRV results and combine them with available Kubios metrics.
    def _build_measurement_payload(self, results, patient_id):
        if not isinstance(results, (list, tuple)) or len(results) != 4:
            print("Cannot save measurement with invalid HRV results.")
            return None

        try:
            rounded_results = [
                round(value, settings.kubios_decimal_places)
                for value in results
            ]
            if not all(math.isfinite(value) for value in rounded_results):
                raise ValueError
            mean_ppi, mean_hr, rmssd, sdnn = rounded_results
            payload = {
                "mac": self.real_mac,
                "timestamp": int(time.time()),
                "mean_hr": mean_hr,
                "mean_ppi": mean_ppi,
                "rmssd": rmssd,
                "sdnn": sdnn,
                "patient_id": patient_id
            }
        except (OverflowError, TypeError, ValueError):
            print("Cannot save measurement with non-numeric HRV results.")
            return None

        payload.update(self._extract_analysis_metrics(self.latest_response))
        return payload

    # Save HRV results and any available analysis metrics for a patient.
    def save_measurement(self, results, patient_id):
        if results is None or patient_id is None:
            print("Cannot save measurement without HRV results and patient ID.")
            return False

        payload = self._build_measurement_payload(results, patient_id)
        if payload is None:
            return False

        for field in self._MEASUREMENT_METRIC_FIELDS:
            if field not in payload:
                print("Kubios response has no", field, "value; omitting it.")

        response = self._database_request(settings.DATABASE_ADD_RECORD_TOPIC, payload)
        if response is None or response.get("message") != "OK":
            print("Unable to save measurement for patient", patient_id)
            return False
        print("Measurement saved for patient", patient_id)
        return True

    # Build the MQTT request asking Kubios to analyze intervals.
    def build_request_payload(self, mac_address, hrv):
        return {
            "mac": mac_address,
            "type": "RRI",
            "data": hrv,
            "analysis": {"type": "readiness"}
        }

    # Saves JSON on the Pico.
    def save_json_to_pico(self, filename, data):
        with open(filename, "w") as file:
            json.dump(data, file)

    # Publish an HRV analysis request unless another request is already active.
    def start_request(self, hrv):
        if self._kubios_request_active:
            print("Kubios request already in progress; skipping duplicate.")
            return False

        self._ensure_mqtt()
        self._subscribe(settings.RESPONSE_TOPIC)
        self.latest_response = None

        request_payload = self.build_request_payload(self.real_mac, hrv)
        message = json.dumps(request_payload).encode()
        print("Published to kubios/request")
        print(message)
        self._client.publish(settings.REQUEST_TOPIC, message)
        self._waiting_since = time.ticks_ms()
        self._kubios_request_active = True
        return True

    # Check for an analysis response and report completion or return timeout.
    def poll(self):
        if self._client is None or not self._kubios_request_active:
            return "error"

        self._client.check_msg()
        if self.latest_response is not None:
            print("Kubios response received:")
            print(json.dumps(self.latest_response))
            self.save_json_to_pico(settings.OUTPUT_FILE, self.latest_response)
            self._kubios_request_active = False
            return self.latest_response

        if time.ticks_diff(
            time.ticks_ms(), self._waiting_since
        ) >= settings.TIMEOUT_MS:
            self._kubios_request_active = False
            return "timeout"
        return None

    # Disconnect the MQTT client and clear connection-specific state.
    def disconnect(self):
        if self._client is not None:
            try:
                self._client.disconnect()
            except OSError:
                pass
        self._client = None
        self._subscriptions = []
        self._kubios_request_active = False
