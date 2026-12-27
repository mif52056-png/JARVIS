from __future__ import annotations

import argparse
import base64
import ctypes
import io
import json
import os
import queue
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

# Calm, measured delivery. This changes pacing, not the identity of the speaker.
PIPER_CONFIG = SynthesisConfig(
    # Deliberate, measured pacing for a calm assistant-style delivery.
    length_scale=1.16,
    noise_scale=0.44,
    noise_w_scale=0.32,
    volume=0.96,
    sentence_silence=0.32,
)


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


def prepare_model_paths(vosk_source: Path, piper_source: Path) -> tuple[Path, Path]:
    cache = get_ascii_model_cache()
    vosk_destination = cache / "vosk-model-small-ru-0.22"
    piper_destination = cache / "ru_RU-denis-medium.onnx"

    vosk_path = copy_model_if_needed(vosk_source, vosk_destination, valid_vosk_model)
    piper_path = copy_model_if_needed(piper_source, piper_destination, valid_piper_model)

    if not str(vosk_path).isascii() or not str(piper_path).isascii():
        raise RuntimeError("Windows вернул путь с символами вне ASCII для нативных голосовых библиотек.")
    return vosk_path, piper_path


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


def synthesize_wav(voice: PiperVoice, text: str) -> bytes:
    target = io.BytesIO()
    with wave.open(target, "wb") as wav_file:
        voice.synthesize_wav(text[:1800], wav_file, syn_config=PIPER_CONFIG)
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
    parser.add_argument("--model", required=True, help="Russian Vosk model directory")
    parser.add_argument("--tts-model", required=True, help="Piper ONNX voice model")
    parser.add_argument("--self-test", action="store_true", help="Load both offline speech models and synthesize a sample")
    args = parser.parse_args()

    vosk_source = Path(args.model)
    piper_source = Path(args.tts_model)
    try:
        if not valid_vosk_model(vosk_source):
            raise RuntimeError(
                "В каталоге распознавания отсутствуют обязательные файлы модели: "
                "am/final.mdl, conf/model.conf, graph/HCLr.fst или graph/Gr.fst."
            )
        if not valid_piper_model(piper_source):
            raise RuntimeError("Не найдена или повреждена автономная модель мужского голоса Piper.")

        emit({"type": "status", "message": "Проверяю и подготавливаю локальные голосовые модели..."})
        vosk_path, piper_path = prepare_model_paths(vosk_source, piper_source)
        memory = available_memory_mb()

        # The user's PC showed 94% RAM usage. Fail clearly before Vosk emits
        # the opaque "Failed to create a model" message from its native library.
        if not args.self_test and memory is not None and memory < 768:
            raise RuntimeError(
                "Для запуска постоянного распознавания желательно не менее 768 МБ свободной RAM. "
                + f"Сейчас доступно около {memory} МБ. Закройте браузер, игры и тяжёлые программы, "
                "затем перезапустите JARVIS."
            )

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

        # Load and generate one short sample in CI to ensure the bundled local voice is usable.
        if args.self_test:
            voice = PiperVoice.load(str(piper_path), use_cuda=False)
            sample = synthesize_wav(voice, "Система готова к работе, сэр.")
            emit({
                "type": "self_test_ok",
                "voskModel": str(vosk_path),
                "piperModel": str(piper_path),
                "sampleBytes": len(sample),
                "availableMemoryMb": memory,
            })
            return 0

        try:
            device = sd.query_devices(kind="input")
        except Exception as exc:
            raise RuntimeError(
                "Модель распознавания загружена, но Windows не предоставила микрофон. "
                "Разрешите доступ в Параметры → Конфиденциальность и безопасность → Микрофон."
            ) from exc

        sample_rate = 16000
        try:
            sd.check_input_settings(device=None, channels=1, dtype="int16", samplerate=sample_rate)
        except Exception:
            sample_rate = int(device.get("default_samplerate") or 16000)
            sd.check_input_settings(device=None, channels=1, dtype="int16", samplerate=sample_rate)

        recognizer = KaldiRecognizer(model, sample_rate)
        recognizer.SetWords(False)

        running.set()
        reader = threading.Thread(target=command_reader, daemon=True)
        reader.start()
        tts = threading.Thread(target=speech_worker, args=(piper_path,), daemon=True)
        tts.start()

        stream = sd.RawInputStream(
            samplerate=sample_rate,
            blocksize=max(1024, int(sample_rate / 4)),
            device=None,
            dtype="int16",
            channels=1,
            callback=audio_callback,
        )
        with stream:
            emit({
                "type": "ready",
                "message": "Офлайн-микрофон активен. Скажите «Джарвис» и команду.",
                "sampleRate": sample_rate,
                "device": device.get("name", "Микрофон по умолчанию"),
                "voice": "Piper ru_RU-denis-medium",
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

                if recognizer.AcceptWaveform(audio):
                    result = json.loads(recognizer.Result())
                    text = str(result.get("text", "")).strip()
                    if text:
                        emit({"type": "recognized", "text": text})

        running.clear()
        speech_resumed.set()
        speech_queue.put(None)
        return 0

    except Exception as exc:
        running.clear()
        emit({
            "type": "error",
            "message": "Голосовой модуль не смог запуститься: " + str(exc)[:700],
            "hint": (
                "Проверьте доступ к микрофону Windows. Модель копируется в ASCII-папку "
                "C:\\ProgramData\\JARVIS\\VoiceModels, чтобы избежать проблем с кириллическим именем профиля."
            ),
        })
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
