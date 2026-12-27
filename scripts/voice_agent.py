from __future__ import annotations

import argparse
import asyncio
import base64
import json
import queue
import sys
import threading
import time
from pathlib import Path

import edge_tts
import sounddevice as sd
from vosk import KaldiRecognizer, Model, SetLogLevel

VOICE_NAME = "ru-RU-DmitryNeural"
VOICE_RATE = "-5%"
VOICE_PITCH = "-8Hz"

audio_queue: queue.Queue[bytes] = queue.Queue(maxsize=96)
speech_queue: queue.Queue[str | None] = queue.Queue()
running = threading.Event()
speaking = threading.Event()
speech_resumed = threading.Event()
stdout_lock = threading.Lock()


def emit(payload: dict) -> None:
    line = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    with stdout_lock:
        sys.stdout.write(line + "\n")
        sys.stdout.flush()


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


async def synthesize(text: str) -> bytes:
    communicator = edge_tts.Communicate(
        text=text[:1800],
        voice=VOICE_NAME,
        rate=VOICE_RATE,
        pitch=VOICE_PITCH,
        volume="+0%",
    )
    chunks: list[bytes] = []
    async for item in communicator.stream():
        if item.get("type") == "audio" and item.get("data"):
            chunks.append(item["data"])
    return b"".join(chunks)


def speech_worker() -> None:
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
            audio = asyncio.run(synthesize(text))
            if not audio:
                raise RuntimeError("Сервис нейроголоса не вернул аудио.")
            emit({
                "type": "audio",
                "mime": "audio/mpeg",
                "data": base64.b64encode(audio).decode("ascii"),
            })
            # The Electron window sends "resume" after the audio has played.
            # A timeout prevents a lost UI event from disabling the microphone forever.
            speech_resumed.wait(timeout=90)
        except Exception as exc:
            emit({
                "type": "tts_error",
                "message": "Не удалось получить нейроголос: " + str(exc)[:350],
            })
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


def configure_stdio() -> None:
    # Node writes UTF-8 JSON to stdin and reads UTF-8 JSON from stdout on Windows.
    for stream in (sys.stdin, sys.stdout):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError):
            pass


def main() -> int:
    configure_stdio()
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--voice", default=VOICE_NAME)
    parser.add_argument("--self-test", action="store_true", help="Load model and audio backend without opening the microphone")
    args = parser.parse_args()

    model_path = Path(args.model)
    if not model_path.is_dir():
        emit({"type": "error", "message": "Не найдена локальная модель русского распознавания."})
        return 2

    try:
        SetLogLevel(-1)
        if args.self_test:
            Model(str(model_path))
            try:
                device_count = len(sd.query_devices())
            except Exception:
                # CI runners may expose no physical audio device; import/driver loading is still tested.
                device_count = -1
            emit({"type": "self_test_ok", "audio_devices_visible": device_count})
            return 0

        emit({"type": "status", "message": "Загружаю локальную модель речи..."})
        model = Model(str(model_path))

        device = sd.query_devices(kind="input")
        sample_rate = int(device.get("default_samplerate") or 16000)
        recognizer = KaldiRecognizer(model, sample_rate)
        recognizer.SetWords(False)

        running.set()
        reader = threading.Thread(target=command_reader, daemon=True)
        reader.start()
        tts = threading.Thread(target=speech_worker, daemon=True)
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
                "message": "Оффлайн-микрофон активен. Скажите «Джарвис» и команду.",
                "sampleRate": sample_rate,
                "device": device.get("name", "Микрофон по умолчанию"),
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
            "message": "Голосовой модуль не смог запустить микрофон: " + str(exc)[:500],
            "hint": "Проверьте разрешение Windows: Параметры → Конфиденциальность и безопасность → Микрофон → Разрешить классическим приложениям доступ к микрофону.",
        })
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
