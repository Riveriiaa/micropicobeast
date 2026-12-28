# MicroPicoBeast

A pulse monitor built by our team at Metropolia University of Applied Sciences. A Raspberry Pi Pico W samples an optical pulse sensor at 250 Hz. The OLED shows the live waveform and heart rate.

![Live pulse waveform on the OLED](docs/waveform.jpg)

## My contribution

I worked on the 30-second recording mode and calculated mean pulse interval, mean heart rate, RMSSD and SDNN from the detected beats. I also worked on the live graph, measurement controls, CSV history and NTP timestamps.

The recording timer counts samples. At 250 Hz, 30 seconds corresponds to 7,500 samples. Recording starts once the beat intervals stabilise and ends on the first accepted beat at or after the time limit.

| Startup and menu | Recording |
| --- | --- |
| ![Welcome screen and four menu options](docs/menu.jpg) | <img src="docs/recording.jpg" width="210" alt="OLED showing the HRV countdown"> |

Photos from our team report. The History menu shows the three most recent entries. Offline measurements are saved with an unknown timestamp if the clock has not synced.

## What we tested

We compared five heart rate readings with a pulse oximeter. The absolute differences were 2, 2, 4, 3 and 4 BPM. This small classroom check covered heart rate only. It did not validate HRV or establish clinical accuracy.

## Source and setup

- [pulse.py](pulse.py) handles sampling, beat detection and HRV calculations.
- [main.py](main.py) controls the menu, measurement states and history.
- [display.py](display.py) draws the OLED screens.
- [kubios.py](kubios.py) communicates with the team's MQTT services.

Use a Pico W with MicroPython, a Crowtail Pulse Sensor v2.0 on GP26, an SSD1306 OLED (SDA GP14, SCL GP15), a rotary encoder (GP10/11, button GP12) and an LED on GP22.

Install a firmware-compatible version of MicroPython's `umqtt.simple` on the board, even for local use. Copy the example configuration to `wlan_settings.py` and enter your own test settings locally. Copy the application Python files and the lib directory to the board, then restart it. The original course broker, database and Kubios proxy are external services and are not included. Use synthetic data for network demos.

This is a portfolio snapshot of a team project. The display, timer and FIFO support modules in lib are dependencies. The screens and firmware reflect our original coursework.

David Korotainen · [GitHub](https://github.com/Riveriiaa)
