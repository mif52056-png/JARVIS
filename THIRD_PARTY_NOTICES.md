# Third-party notices — JARVIS 1.5.2

## Vosk speech recognition engine
- Package: vosk 0.3.45
- License: Apache License 2.0
- Source: https://github.com/alphacep/vosk-api
- Package: https://pypi.org/project/vosk/
- Runs locally for Russian speech recognition.

## Russian Vosk model
- Model: vosk-model-small-ru-0.22
- License: Apache License 2.0
- Catalogue/download: https://alphacephei.com/vosk/models
- Used locally on the user's computer.

## Piper TTS engine
- Package: piper-tts 1.9.2
- License: GPL-3.0-or-later
- Source and license: https://github.com/OHF-Voice/piper1-gpl
- Python API: https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/API_PYTHON.md
- Piper is packaged in the separate JarvisVoice.exe helper. Source of the helper is in scripts/voice_agent.py and its build workflow. The helper communicates with JARVIS using JSON messages over stdin/stdout.

## Russian Piper voice model
- Model: ru_RU-ruslan-medium.onnx
- Model card dataset license: CC BY-NC-SA 4.0; this voice is for non-commercial use and the attribution/share-alike terms apply.
- Source: https://huggingface.co/rhasspy/piper-voices/tree/main/ru/ru_RU/ruslan/medium
- Dataset: https://ruslan-corpus.github.io/
- Attribution: Russian Ruslan voice corpus, distributed via rhasspy/piper-voices; the model card identifies the Ruslan Corpus and rdh base model.
- Used locally for offline Russian speech synthesis. No metallic post-processing, reverb, pitch shifting or playback-rate changes are applied.

## SoundDevice
- Package: sounddevice 0.5.6
- License: MIT
- Source: https://github.com/spatialaudio/python-sounddevice
- Package: https://pypi.org/project/sounddevice/

## PyInstaller
- Package: PyInstaller 6.22.3 (build-time tool)
- License: GPLv2-or-later with the PyInstaller exception
- Source and license: https://github.com/pyinstaller/pyinstaller

## Voice and privacy behaviour
- Microphone audio is processed locally by Vosk.
- Text-to-speech is performed locally by Piper. Internet access is not needed to listen or speak.
- No microphone recording or assistant reply text is sent to a cloud speech service.
- The microphone remains active only while JARVIS is running, explicit in-app consent has been given, and the “Always listen for ‘Jarvis’” setting is enabled.
- JARVIS requests microphone access through Electron's media permission flow and enumerates available recording devices. Windows' global desktop-app microphone setting may also need to be enabled.
- Voice models are copied to an ASCII-only Windows path under ProgramData or the Public profile when required. This avoids native-library problems with non-ASCII Windows user-profile paths.
