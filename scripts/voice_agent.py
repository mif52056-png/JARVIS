from __future__ import annotations

import argparse
import base64
import ctypes
import io
import json
import os
import queue
import re
import shutil
import sys
import threading
import time
import wave
from pathlib import Path

import sounddevice as sd
from piper_tts import PiperVoice, SynthesisConfig
from vosk import KaldiRecognizer, Model, SetLogLevel

audio_queue: queue.Queue[bytes] = queue.Queue(maxsize=96)
speech_queue: queue.Queue[str | None] = queue.Queue()
running = threading.Event()
speaking = threading.Event()
speech_resumed = threading.Event()
stdout_lock = threading.Lock()

# Use the model's documented neutral inference settings. The previous custom
# slow-down and extra pauses made Russian consonants sound drawn-out and blurred.
PIPER_CONFIG = SynthesisConfig(
    length_scale=1.0,
    noise_scale=0.5,
    noise_w_scale=0.333,
    volume=1.0,
    sentence_silence=0.16,
)


def speech_config_for_utterance(text: str) -> SynthesisConfig:
    """Add modest sentence-specific intonation without pitch-shifting the voice."""
    value = str(text or "").strip()
    if value.endswith("!"):
        return SynthesisConfig(
            length_scale=0.98,
            noise_scale=0.62,
            noise_w_scale=0.48,
            volume=1.0,
            sentence_silence=0.14,
        )
    if value.endswith("?"):
        return SynthesisConfig(
            length_scale=1.0,
            noise_scale=0.56,
            noise_w_scale=0.42,
            volume=1.0,
            sentence_silence=0.18,
        )
    return PIPER_CONFIG


def configure_stdio() -> None:
    # Node/Electron exchanges UTF-8 JSON with this process on Windows.
    for stream in (sys.stdin, sys.stdout):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError):
            pass


def emit(payload: dict) -> None:
    line = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    with stdout_lock:
        sys.stdout.write(line + "\n")
        sys.stdout.flush()


def available_memory_mb() -> int | None:
    if os.name != "nt":
        try:
            pages = os.sysconf("SC_AVPHYS_PAGES")
            page_size = os.sysconf("SC_PAGE_SIZE")
            return int(pages * page_size / (1024 * 1024))
        except (AttributeError, OSError, ValueError):
            return None

    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    status = MEMORYSTATUSEX()
    status.dwLength = ctypes.sizeof(status)
    try:
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return int(status.ullAvailPhys / (1024 * 1024))
    except Exception:
        pass
    return None


def valid_vosk_model(path: Path) -> bool:
    required = (
        path / "am" / "final.mdl",
        path / "conf" / "model.conf",
        path / "graph" / "HCLr.fst",
        path / "graph" / "Gr.fst",
    )
    return all(item.is_file() and item.stat().st_size > 0 for item in required)


def valid_piper_model(path: Path) -> bool:
    config = Path(str(path) + ".json")
    return path.is_file() and path.stat().st_size > 10_000_000 and config.is_file() and config.stat().st_size > 1000


def copy_model_if_needed(source: Path, destination: Path, validator) -> Path:
    source = source.resolve()
    if not source.exists():
        raise FileNotFoundError(f"Файл модели не найден: {source}")
    if validator(destination):
        return destination

    if not validator(source):
        raise RuntimeError(f"Модель неполная или повреждена: {source}")

    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".installing")
    if temporary.exists():
        shutil.rmtree(temporary, ignore_errors=True)

    if source.is_dir():
        shutil.copytree(source, temporary)
        if destination.exists():
            shutil.rmtree(destination, ignore_errors=True)
        temporary.rename(destination)
    else:
        temporary.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, temporary / source.name)
        shutil.copy2(Path(str(source) + ".json"), temporary / (source.name + ".json"))
        final_file = destination.parent / source.name
        final_json = Path(str(final_file) + ".json")
        temporary_file = temporary / source.name
        temporary_json = Path(str(temporary_file) + ".json")
        # Remove an old incomplete copy before replacing it.
        if final_file.exists():
            final_file.unlink()
        if final_json.exists():
            final_json.unlink()
        shutil.move(str(temporary_file), str(final_file))
        shutil.move(str(temporary_json), str(final_json))
        shutil.rmtree(temporary, ignore_errors=True)
        destination = final_file

    if not validator(destination):
        raise RuntimeError(f"Не удалось проверить скопированную модель: {destination}")
    return destination


def short_ascii_path(path: Path) -> Path | None:
    """Use the Windows 8.3 path when available; Vosk's native loader may reject Cyrillic paths."""
    if os.name != "nt":
        return path if str(path).isascii() else None
    try:
        buffer = ctypes.create_unicode_buffer(32768)
        result = ctypes.windll.kernel32.GetShortPathNameW(str(path), buffer, len(buffer))
        if result and result < len(buffer):
            candidate = Path(buffer.value)
            if str(candidate).isascii() and candidate.exists():
                return candidate
    except Exception:
        pass
    return None


def get_ascii_model_cache() -> Path:
    candidates = []
    program_data = os.environ.get("PROGRAMDATA", r"C:\ProgramData")
    public_root = os.environ.get("PUBLIC", r"C:\Users\Public")

    candidates.append(Path(program_data) / "JARVIS" / "VoiceModels")
    candidates.append(Path(public_root) / "Documents" / "JARVIS" / "VoiceModels")
    candidates.append(Path(r"C:\JARVISVoiceModels"))

    for candidate in candidates:
        if not str(candidate).isascii():
            continue
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            probe = candidate / ".write-test"
            probe.write_text("ok", encoding="ascii")
            probe.unlink()
            return candidate
        except (OSError, PermissionError):
            continue

    raise RuntimeError(
        "Не удалось создать папку для голосовых моделей с ASCII-путём. "
        "Проверьте права записи в C:\\ProgramData или C:\\Users\\Public."
    )


def prepare_model_paths(vosk_source: Path, vosk_en_source: Path | None, piper_source: Path) -> tuple[Path, Path | None, Path]:
    cache = get_ascii_model_cache()
    vosk_destination = cache / "vosk-model-small-ru-0.22"
    vosk_en_destination = cache / "vosk-model-small-en-us-0.15"
    piper_destination = cache / "ru_RU-ruslan-medium.onnx"

    vosk_path = copy_model_if_needed(vosk_source, vosk_destination, valid_vosk_model)
    vosk_en_path = None
    if vosk_en_source and valid_vosk_model(vosk_en_source):
        vosk_en_path = copy_model_if_needed(vosk_en_source, vosk_en_destination, valid_vosk_model)
    piper_path = copy_model_if_needed(piper_source, piper_destination, valid_piper_model)

    for candidate in (vosk_path, vosk_en_path, piper_path):
        if candidate is not None and not str(candidate).isascii():
            raise RuntimeError("Windows вернул путь с символами вне ASCII для нативных голосовых библиотек.")
    return vosk_path, vosk_en_path, piper_path




def enumerate_input_devices():
    """Enumerate all input endpoints exposed by Windows/PortAudio."""
    try:
        raw_devices = list(sd.query_devices())
        host_apis = list(sd.query_hostapis())
    except Exception as exc:
        raise RuntimeError("Не удалось получить список аудиоустройств Windows: " + str(exc)[:350]) from exc

    try:
        default_index = int(sd.default.device[0])
    except Exception:
        default_index = -1

    devices = []
    counts = {}
    default_key = ""
    for index, info in enumerate(raw_devices):
        channels = int(info.get("max_input_channels", 0) or 0)
        if channels < 1:
            continue
        host_index = int(info.get("hostapi", -1))
        host_name = str(host_apis[host_index].get("name", "Audio")) if 0 <= host_index < len(host_apis) else "Audio"
        name = str(info.get("name") or f"Микрофон {index}")
        base = f"{host_name}::{name}"
        counts[base] = counts.get(base, 0) + 1
        key = base if counts[base] == 1 else f"{base}::{counts[base]}"
        entry = {
            "index": index,
            "key": key,
            "name": name,
            "hostApi": host_name,
            "channels": channels,
            "defaultSampleRate": int(float(info.get("default_samplerate") or 16000)),
            "isDefault": index == default_index,
        }
        devices.append(entry)
        if index == default_index:
            default_key = key

    if not default_key and devices:
        default_key = devices[0]["key"]
    emit({"type": "devices", "devices": devices, "defaultKey": default_key})
    if not devices:
        raise RuntimeError("Windows не обнаружила ни одного устройства записи. Подключите микрофон и проверьте Параметры → Система → Звук → Ввод.")
    return devices


def choose_input_device(devices, selected_key):
    selected = next((d for d in devices if selected_key and d["key"] == selected_key), None)
    if selected is None:
        selected = next((d for d in devices if d["isDefault"]), devices[0])
        if selected_key:
            emit({
                "type": "status",
                "state": "starting",
                "message": "Сохранённый микрофон больше не найден. Использую устройство по умолчанию: " + selected["name"],
            })

    rates = [16000, 22050, 24000, 32000, 44100, 48000, int(selected["defaultSampleRate"] or 16000)]
    tested = set()
    for rate in rates:
        if rate in tested:
            continue
        tested.add(rate)
        try:
            sd.check_input_settings(device=selected["index"], channels=1, dtype="int16", samplerate=rate)
            return selected, rate
        except Exception:
            pass

    raise RuntimeError(
        "Микрофон «" + selected["name"] + "» найден, но не поддерживает проверенные форматы записи. "
        "Выберите другое устройство в настройках JARVIS или Windows."
    )


def audio_callback(indata, frames, time_info, status) -> None:
    if not running.is_set() or speaking.is_set():
        return
    try:
        audio_queue.put_nowait(bytes(indata))
    except queue.Full:
        try:
            audio_queue.get_nowait()
        except queue.Empty:
            pass
        try:
            audio_queue.put_nowait(bytes(indata))
        except queue.Full:
            pass


def split_speech_text(text: str, max_chars: int = 220) -> list[str]:
    """Keep normal sentences together, but avoid very long paragraphs as one utterance."""
    normalized = re.sub(r"\s+", " ", str(text or "")).strip()
    if not normalized:
        return []

    sentences = re.split(r"(?<=[.!?…])\s+", normalized)
    chunks: list[str] = []
    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
        if len(sentence) <= max_chars:
            chunks.append(sentence)
            continue

        pieces = re.split(r"(?<=[,;:—])\s+", sentence)
        current = ""
        for piece in pieces:
            piece = piece.strip()
            if not piece:
                continue
            if len(piece) > max_chars:
                for word in piece.split():
                    candidate = (current + " " + word).strip()
                    if current and len(candidate) > max_chars:
                        chunks.append(current)
                        current = word
                    else:
                        current = candidate
                continue
            candidate = (current + " " + piece).strip()
            if current and len(candidate) > max_chars:
                chunks.append(current)
                current = piece
            else:
                current = candidate
        if current:
            chunks.append(current)

    return chunks


def synthesize_wav(voice: PiperVoice, text: str) -> bytes:
    """Synthesize sentence-sized parts and join PCM without pitch/time distortion."""
    parts = split_speech_text(str(text or "")[:1800])
    if not parts:
        raise RuntimeError("Текст для озвучивания пустой.")

    pcm_parts: list[bytes] = []
    reference_params = None
    reference_signature = None
    for part in parts:
        target = io.BytesIO()
        with wave.open(target, "wb") as wav_file:
            voice.synthesize_wav(part, wav_file, syn_config=speech_config_for_utterance(part))
        target.seek(0)
        with wave.open(target, "rb") as wav_file:
            params = wav_file.getparams()
            frames = wav_file.readframes(wav_file.getnframes())

        signature = (params.nchannels, params.sampwidth, params.framerate, params.comptype)
        if reference_params is None:
            reference_params = params
            reference_signature = signature
        elif signature != reference_signature:
            raise RuntimeError("Piper вернул несовместимые аудиоформаты для частей ответа.")
        if not frames:
            raise RuntimeError("Piper вернул пустую аудиочасть.")
        pcm_parts.append(frames)
        if len(parts) > 1:
            silence_frames = max(1, int(params.framerate * 0.12))
            pcm_parts.append(b"\x00" * silence_frames * params.nchannels * params.sampwidth)

    target = io.BytesIO()
    with wave.open(target, "wb") as output:
        output.setparams(reference_params)
        output.writeframes(b"".join(pcm_parts))
    audio = target.getvalue()
    if len(audio) < 1000:
        raise RuntimeError("Офлайн-движок Piper вернул пустое аудио.")
    return audio


def speech_worker(tts_model_path: Path) -> None:
    voice: PiperVoice | None = None
    while running.is_set():
        try:
            text = speech_queue.get(timeout=0.25)
        except queue.Empty:
            continue
        if text is None:
            break

        speaking.set()
        speech_resumed.clear()
        try:
            if voice is None:
                emit({"type": "status", "state": "speaking", "message": "Загружаю автономный мужской голос..."})
                voice = PiperVoice.load(str(tts_model_path), use_cuda=False)

            audio = synthesize_wav(voice, text)
            emit({
                "type": "audio",
                "mime": "audio/wav",
                "data": base64.b64encode(audio).decode("ascii"),
            })
            # Electron resumes microphone capture after the response finishes playing.
            speech_resumed.wait(timeout=90)
        except Exception as exc:
            emit({
                "type": "tts_error",
                "message": "Не удалось синтезировать автономный голос: " + str(exc)[:450],
            })
            # Keep microphone capture paused while the renderer uses its offline Windows fallback voice.
            speech_resumed.wait(timeout=90)
        finally:
            speaking.clear()
            speech_resumed.clear()
            while not audio_queue.empty():
                try:
                    audio_queue.get_nowait()
                except queue.Empty:
                    break


def command_reader() -> None:
    for line in sys.stdin:
        if not running.is_set():
            break
        try:
            command = json.loads(line)
        except json.JSONDecodeError:
            continue

        action = command.get("type")
        if action == "speak":
            text = str(command.get("text", "")).strip()
            if text:
                speech_queue.put(text[:1800])
        elif action == "resume":
            speech_resumed.set()
        elif action == "stop":
            running.clear()
            speech_resumed.set()
            speech_queue.put(None)
            break


def main() -> int:
    configure_stdio()
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="", help="Russian Vosk model directory")
    parser.add_argument("--model-en", default="", help="Optional English Vosk model directory")
    parser.add_argument("--tts-model", required=True, help="Piper ONNX voice model")
    parser.add_argument("--device-key", default="", help="Selected Windows microphone key")
    parser.add_argument("--self-test", action="store_true", help="Load both offline speech models and synthesize a sample")
    parser.add_argument("--tts-only", action="store_true", help="Run offline Piper speech output without requiring microphone or Vosk")
    args = parser.parse_args()

    vosk_source = Path(args.model)
    vosk_en_source = Path(args.model_en) if args.model_en else None
    piper_source = Path(args.tts_model)
    try:
        if not valid_piper_model(piper_source):
            raise RuntimeError("Не найдена или повреждена автономная модель мужского голоса Piper.")

        emit({"type": "status", "message": "Проверяю и подготавливаю локальную модель голоса Piper..."})
        cache = get_ascii_model_cache()
        piper_path = copy_model_if_needed(
            piper_source,
            cache / "ru_RU-ruslan-medium.onnx",
            valid_piper_model,
        )

        # Speech output is a separate service: it must work even when microphone
        # permission is denied, no input device exists, or Vosk cannot allocate RAM.
        if args.tts_only:
            running.set()
            reader = threading.Thread(target=command_reader, daemon=True)
            reader.start()
            tts = threading.Thread(target=speech_worker, args=(piper_path,), daemon=True)
            tts.start()
            emit({
                "type": "ready",
                "state": "speaking-ready",
                "message": "Автономный голос Piper готов. Микрофон для озвучивания не требуется.",
                "voice": "Piper ru_RU-ruslan-medium",
                "offline": True,
                "microphoneAvailable": False,
            })
            while running.is_set():
                time.sleep(0.2)
            speech_resumed.set()
            speech_queue.put(None)
            return 0

        if not valid_vosk_model(vosk_source):
            raise RuntimeError(
                "В каталоге распознавания отсутствуют обязательные файлы модели: "
                "am/final.mdl, conf/model.conf, graph/HCLr.fst или graph/Gr.fst."
            )
        vosk_path, vosk_en_path, _ = prepare_model_paths(vosk_source, vosk_en_source, piper_source)
        memory = available_memory_mb()

        # No arbitrary 768 MB cutoff. Try the small Vosk model and report its real allocation error.
        if not args.self_test and memory is not None and memory < 500:
            emit({
                "type": "warning",
                "message": f"Свободно только {memory} МБ RAM. Попробую запустить голосовой модуль; если памяти действительно не хватит, покажу точную ошибку.",
                "availableMemoryMb": memory,
            })

        SetLogLevel(-1)
        emit({
            "type": "status",
            "message": "Загружаю локальное распознавание речи...",
            "availableMemoryMb": memory,
            "modelPath": str(vosk_path),
        })

        try:
            model = Model(str(vosk_path))
        except Exception as exc:
            memory_hint = (
                f" Доступно оперативной памяти: {memory} МБ."
                if memory is not None else ""
            )
            raise RuntimeError(
                f"Vosk не смог открыть модель по ASCII-пути {vosk_path}: {exc}.{memory_hint} "
                "Проверьте свободную память и целостность установки."
            ) from exc

        english_model = None
        if vosk_en_path is not None:
            try:
                english_model = Model(str(vosk_en_path))
            except Exception as exc:
                raise RuntimeError("Не удалось загрузить английскую модель Vosk: " + str(exc)[:300]) from exc

        # Load and generate one short sample in CI to ensure the bundled local voice is usable.
        if args.self_test:
            voice = PiperVoice.load(str(piper_path), use_cuda=False)
            sample = synthesize_wav(voice, "Система готова к работе. Я слышу вас отчётливо. Все основные модули активны.")
            emit({
                "type": "self_test_ok",
                "voskModel": str(vosk_path),
                "piperModel": str(piper_path),
                "sampleBytes": len(sample),
                "englishModel": str(vosk_en_path) if vosk_en_path else None,
                "availableMemoryMb": memory,
            })
            return 0

        devices = enumerate_input_devices()
        device, sample_rate = choose_input_device(devices, args.device_key)

        recognizer = KaldiRecognizer(model, sample_rate)
        recognizer.SetWords(False)
        english_recognizer = KaldiRecognizer(english_model, sample_rate) if english_model is not None else None
        if english_recognizer is not None:
            english_recognizer.SetWords(False)

        running.set()
        reader = threading.Thread(target=command_reader, daemon=True)
        reader.start()
        tts = threading.Thread(target=speech_worker, args=(piper_path,), daemon=True)
        tts.start()

        stream = sd.RawInputStream(
            samplerate=sample_rate,
            blocksize=max(1024, int(sample_rate / 4)),
            device=device["index"],
            dtype="int16",
            channels=1,
            callback=audio_callback,
        )
        with stream:
            emit({
                "type": "ready",
                "message": "Офлайн-микрофон активен. Скажите «Джарвис» и команду.",
                "sampleRate": sample_rate,
                "device": device["name"],
                "deviceKey": device["key"],
                "hostApi": device["hostApi"],
                "voice": "Piper ru_RU-ruslan-medium",
                "offline": True,
                "availableMemoryMb": memory,
            })
            while running.is_set():
                if speaking.is_set():
                    time.sleep(0.05)
                    continue
                try:
                    audio = audio_queue.get(timeout=0.35)
                except queue.Empty:
                    continue

                candidates = []
                if recognizer.AcceptWaveform(audio):
                    candidates.append(json.loads(recognizer.Result()))
                if english_recognizer is not None and english_recognizer.AcceptWaveform(audio):
                    candidates.append(json.loads(english_recognizer.Result()))
                if candidates:
                    def script_score(item):
                        value = str(item.get("text", "")).strip()
                        latin = len(re.findall(r"[a-z]", value, flags=re.I))
                        cyrillic = len(re.findall(r"[а-яё]", value, flags=re.I))
                        return (max(latin, cyrillic), len(value))
                    best = max(candidates, key=script_score)
                    recognized = str(best.get("text", "")).strip()
                    if recognized:
                        emit({"type": "recognized", "text": recognized})

        running.clear()
        speech_resumed.set()
        speech_queue.put(None)
        return 0

    except Exception as exc:
        running.clear()
        emit({
            "type": "error",
            "category": "microphone" if any(word in str(exc).lower() for word in ("микрофон", "устройств записи", "аудиоустройств")) else "voice",
            "message": "Голосовой модуль не смог запуститься: " + str(exc)[:700],
            "hint": (
                "Проверьте доступ к микрофону Windows. Модель копируется в ASCII-папку "
                "C:\\ProgramData\\JARVIS\\VoiceModels, чтобы избежать проблем с кириллическим именем профиля."
            ),
        })
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
