import json
import threading
import queue
import os
import re
from urllib.parse import urlsplit
from datetime import datetime, timezone

import serial
import httpx

PORT = os.getenv("AGROSCAN_SERIAL_PORT", "COM3")
BAUDRATE = 115200
API_URL = os.getenv("AGROSCAN_API_URL", "https://agroscan-api-2026.vercel.app/api/iot/measurements")

write_lock = threading.Lock()
running = True


def send_command(ser):
    global running

    print("\nComandos disponibles: TARE, CAL 500, SAVE, STATUS")
    print("Escribe un comando y presiona Enter.\n")

    while running:
        try:
            command = input("ESP32> ").strip()

            if not command:
                continue

            command = command.strip().upper()

            if command not in ("TARE", "SAVE", "STATUS") and not command.startswith("CAL "):
                print("Comando no reconocido.")
                continue

            with write_lock:
                ser.write((command + "\n").encode("utf-8"))
                ser.flush()

            print(f"Comando enviado: {command}")

        except (EOFError, KeyboardInterrupt):
            break
        except Exception as exc:
            print(f"Error enviando comando: {exc}")
            break



def upload_measurements(client, pending, stop):
    while not stop.is_set():
        try:
            payload = pending.get(timeout=0.2)
        except queue.Empty:
            continue

        try:
            response = client.post(API_URL, json=payload)
            response.raise_for_status()
            result = response.json()

            print(
                f"[API OK] Peso: {payload['weight_g']} g | "
                f"Estable: {payload['stable']} | "
                f"Duplicado: {result.get('duplicate')}",
                flush=True
            )

        except httpx.HTTPStatusError as exc:
            print(f"[API ERROR] HTTP {exc.response.status_code}")

        except httpx.RequestError as exc:
            print(f"[API ERROR] {exc}")


def main():
    global running

    credential = os.getenv('AGROSCAN_DEVICE_TOKEN', '')
    target = urlsplit(API_URL)
    if not re.fullmatch(r'agd_[A-Za-z0-9_-]{43}', credential):
        raise SystemExit('Configura AGROSCAN_DEVICE_TOKEN antes de conectar el dispositivo.')
    if (target.scheme not in ('http', 'https') or not target.hostname or target.username or target.password
            or target.query or target.fragment or (target.scheme == 'http' and target.hostname not in ('localhost', '127.0.0.1', '::1'))):
        raise SystemExit('Se exige HTTPS remoto o HTTP local sin credenciales en la URL.')

    print("================================")
    print(" AGROSCAN - PUENTE SERIAL ESP32")
    print("================================")

    with serial.Serial(PORT, BAUDRATE, timeout=1) as ser:
        print(f"Puerto conectado: {PORT}")
        print(f"Velocidad: {BAUDRATE}")
        print("Esperando reinicio y telemetría del ESP32...")

        with httpx.Client(timeout=30.0, follow_redirects=False, headers={'Authorization': 'Bearer ' + credential}) as client:
            pending = queue.Queue(maxsize=1)
            stop = threading.Event()

            uploader = threading.Thread(
                target=upload_measurements,
                args=(client, pending, stop),
                daemon=True
            )
            uploader.start()

            input_thread = threading.Thread(
                target=send_command,
                args=(ser,),
                daemon=True
            )
            input_thread.start()

            try:
                while True:
                    raw = ser.readline()

                    if not raw:
                        continue

                    line = raw.decode("utf-8", errors="replace").strip()

                    if not line.startswith("{"):
                        print(f"[SERIAL] {line}")
                        continue

                    try:
                        data = json.loads(line)
                    except json.JSONDecodeError:
                        print("[JSON] Mensaje inválido")
                        continue

                    if data.get("type") in ("event", "calibration"):
                        print(f"[ESP32] {data}")
                        continue

                    if data.get("type") != "telemetry":
                        continue

                    print(
                        f"[BALANZA] Estado: {data.get('status')} | "
                        f"RAW: {data.get('raw_mean')}"
                    )

                    measurement = data.get("measurement")

                    if not isinstance(measurement, dict):
                        continue

                    # El firmware no envía observed_at.
                    # El backend exige este campo.
                    payload = dict(measurement)
                    payload["observed_at"] = (
                        datetime.now(timezone.utc).isoformat()
                    )

                    try:
                        pending.put_nowait(payload)
                    except queue.Full:
                        try:
                            pending.get_nowait()
                        except queue.Empty:
                            pass
                        pending.put_nowait(payload)

            except KeyboardInterrupt:
                print("\nCerrando puente serial...")

            finally:
                running = False
                stop.set()
                uploader.join(timeout=31)

    print("Puente serial cerrado.")


if __name__ == "__main__":
    main()
