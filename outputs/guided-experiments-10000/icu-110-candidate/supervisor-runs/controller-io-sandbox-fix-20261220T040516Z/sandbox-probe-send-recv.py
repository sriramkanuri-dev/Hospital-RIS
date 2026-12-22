import socket, subprocess, sys, os
a, b = socket.socketpair()
a.sendall(b"x"); print("in-process socketpair:", b.recv(1))
p, c = socket.socketpair()
child = subprocess.Popen([sys.executable, "-c",
    "import socket,sys; s=socket.socket(fileno=int(sys.argv[1])); s.sendall(b'hello\\n'); print('child sent', flush=True)",
    str(c.fileno())], pass_fds=(c.fileno(),))
c.close(); print("parent got:", p.recv(100)); child.wait(); print("child rc", child.returncode)
