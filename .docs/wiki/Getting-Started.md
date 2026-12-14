# Getting started

Needs Node 22.12 or newer and Python 3.12 or newer; Rust only for the desktop app.

```sh
./formmark_oc_install    # the engine's venv and the window's packages
./formmark               # engine on 127.0.0.1:8430, window on http://localhost:5430
./formmark doctor        # checks the toolchain, the installs and the ports
```

On Windows use `formmark_oc_install.bat` and `formmark.bat`. The desktop app: `./formmark install-desktop`, then `./formmark desktop dev`, or `./build_app` to build and install it.

| Service | Address |
| --- | --- |
| Window | http://localhost:5430 |
| Window preview | http://localhost:5431 |
| Engine | http://127.0.0.1:8430 (`FORMMARK_PORT` moves it) |
