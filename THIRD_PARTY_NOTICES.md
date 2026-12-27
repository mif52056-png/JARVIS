# Third-party notices — JARVIS 1.3.0

JARVIS includes or downloads the following third-party components for its optional always-on voice assistant. Their license texts and source are available at the links below.

## Vosk speech recognition engine

- Package: `vosk` 0.3.45
- License: Apache License 2.0
- Source: https://github.com/alphacep/vosk-api
- Package: https://pypi.org/project/vosk/

## Russian acoustic/language model

- Model: `vosk-model-small-ru-0.22` (approximately 45 MB)
- License: Apache License 2.0
- Model catalogue and download: https://alphacephei.com/vosk/models
- The model is used locally on the computer for Russian speech recognition.

## SoundDevice

- Package: `sounddevice` 0.5.6
- License: MIT
- Source: https://github.com/spatialaudio/python-sounddevice
- Package: https://pypi.org/project/sounddevice/

## edge-tts

- Package: `edge-tts` 7.4.3
- License expression: LGPL-3.0-only AND MIT
- Source: https://github.com/rany2/edge-tts
- Package: https://pypi.org/project/edge-tts/
- Used to request Microsoft Edge's online text-to-speech service.

The voice runtime is a separate helper process and communicates with JARVIS through JSON messages over standard input/output. It can be replaced or rebuilt independently. Its build source is in `scripts/voice_agent.py`.

## PyInstaller

- Package: `PyInstaller` 6.22.3 (build-time tool)
- License: GPLv2-or-later with the PyInstaller exception
- Source and license: https://github.com/pyinstaller/pyinstaller

## Voice and privacy behaviour

- Microphone audio is processed locally by Vosk. JARVIS does not upload microphone recordings to the text-to-speech service.
- When spoken replies are enabled, the text of JARVIS's reply is sent to the online Microsoft Edge TTS service to synthesize speech. Internet access is therefore needed for the neural voice.
- If the online voice service is unavailable, JARVIS falls back to the speech synthesis voices installed with Windows/Chromium.
- The microphone remains active only while the JARVIS application is running and the “Always listen for ‘Jarvis’” setting is enabled.
