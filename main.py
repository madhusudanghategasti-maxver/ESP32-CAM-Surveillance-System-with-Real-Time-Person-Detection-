import camera
import network
import socket
import gc
import machine
import time
import _thread

# ───────────────── WIFI ─────────────────
ssid = "LXX518"
password = "wajid1234"

wifi = network.WLAN(network.STA_IF)
wifi.active(True)
wifi.connect(ssid, password)

_timeout = time.ticks_add(time.ticks_ms(), 15000)  # 15s connect timeout
while not wifi.isconnected():
    if time.ticks_diff(_timeout, time.ticks_ms()) <= 0:
        raise RuntimeError("Wi-Fi connect timed out")
    time.sleep(0.2)

print(wifi.ifconfig())

# ───────────────── CAMERA ─────────────────
camera.init()
camera.framesize(0)
camera.quality(30)


# ───────────────── BUZZER SERVER ─────────────────
def buzzer_server():
    addr = socket.getaddrinfo('0.0.0.0', 81)[0][-1]
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(addr)
    s.listen(1)
    print("Buzzer server ready")

    while True:
        client, addr = s.accept()
        try:
            request = client.recv(1024)
            if request and b"/beep" in request:
                print("BEEP!")
                speaker = machine.PWM(machine.Pin(12))
                try:
                    speaker.freq(1000)
                    speaker.duty(512)
                    time.sleep(2)
                finally:
                    speaker.deinit()
            client.send(b"HTTP/1.1 200 OK\r\n\r\nOK")
        except Exception as e:
            print("Buzzer error:", e)
        finally:
            client.close()


# START BUZZER THREAD
_thread.start_new_thread(buzzer_server, ())

# ───────────────── STREAM SERVER ─────────────────
addr = socket.getaddrinfo('0.0.0.0', 80)[0][-1]
server = socket.socket()
server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
server.bind(addr)
server.listen(1)
print("STREAM READY")

while True:
    client, addr = server.accept()
    try:
        client.recv(1024)
        client.send(
            b'HTTP/1.1 200 OK\r\n'
            b'Content-Type: multipart/x-mixed-replace; boundary=frame\r\n\r\n'
        )
        while True:
            gc.collect()
            img = camera.capture()
            if img:
                client.send(b'--frame\r\n')
                client.send(b'Content-Type: image/jpeg\r\n')
                client.send(
                    b'Content-Length: ' +
                    str(len(img)).encode() +
                    b'\r\n\r\n'
                )
                client.send(img)
                client.send(b'\r\n')
    except Exception as e:
        print("Stream error:", e)
    finally:
        client.close()