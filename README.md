# V-CONNECT Meeting Platform

This first combined build uses the uploaded PENTA MEET HTML design language for the V-CONNECT landing page and brings it together with the Flask + MySQL + Flask-SocketIO meeting backend from `New folder(3).zip`. The custom on-screen keyboard from the original HTML is not included.

## Features included in this build
- V-CONNECT landing page using the first HTML file's navy/orange visual style
- Registration and login with Werkzeug password hashing
- MySQL-backed meeting creation and meeting-code lookup
- Meeting dashboard and WhatsApp share link (opens a prefilled WhatsApp message; user presses Send)
- WebRTC camera/microphone, screen sharing, chat, raise-hand/reaction placeholders, leave and host end controls

## Requirements
- Python 3.10+
- XAMPP MySQL or MySQL Server
- A modern browser; camera/microphone and screen sharing require localhost or HTTPS

## Setup in VS Code
1. Extract this ZIP and open the `V-CONNECT` folder in VS Code.
2. Start **MySQL** in XAMPP.
3. Open phpMyAdmin and import `database.sql`.
4. Create a virtual environment: `python -m venv .venv`
5. Activate it on Windows: `.venv\Scripts\activate`
6. Install packages: `pip install -r requirements.txt`
7. Copy `.env.example` to `.env`; set your MySQL password if you have one and replace `SECRET_KEY`.
8. Run: `python app.py`
9. Open `http://127.0.0.1:5000`

## Important notes
- The project is currently configured for local development, not production deployment. Do not expose the Flask development server to the public internet.
- WhatsApp sharing currently uses `wa.me` and does not send messages automatically. Automatic sends require WhatsApp Business Cloud API configuration, approved templates where applicable, and recipient opt-in.
- WebRTC uses a public STUN server. For reliable calls across strict networks, configure a TURN service.
- Raise-hand and reaction controls currently add local chat notices; synchronized server-side reactions/voting and meeting history improvements are future integration work.
- The original first HTML file included its own custom WebSocket app. This build uses the Flask-SocketIO backend instead, so the two independent signaling implementations are not run together.
