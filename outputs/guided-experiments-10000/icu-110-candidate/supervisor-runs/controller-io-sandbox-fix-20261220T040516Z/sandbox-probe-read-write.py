import socket, subprocess, sys, os
a, b = socket.socketpair()
os.write(a.fileno(), b"x"); print("os.write/os.read on socketpair:", os.read(b.fileno(), 1))
p, c = socket.socketpair()
child = subprocess.Popen([sys.executable, "-c",
    "import os,sys; fd=int(sys.argv[1]); os.write(fd, b'hello\\n'); print('child read', os.read(fd, 10), flush=True)",
    str(c.fileno())], pass_fds=(c.fileno(),))
c.close(); print("parent got:", os.read(p.fileno(), 100)); os.write(p.fileno(), b"ack\n"); child.wait(); print("child rc", child.returncode)
