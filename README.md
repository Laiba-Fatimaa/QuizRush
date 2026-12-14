# QuizRush – Multiplayer TCP Quiz Game

QuizRush is a real-time multiplayer buzzer quiz application developed using Python TCP socket programming. It allows up to four players to connect to a central server, compete to buzz in first, and answer networking-related multiple-choice questions.

The server manages player connections, buzzer requests, questions, scores, and game progress, while the Tkinter graphical interface provides an interactive gaming experience.

## Features

- **Multiplayer Support:** Supports up to four players, including the host.
- **Host Controls:** The player running the server can also participate as the host. If no local host joins, the first connected player becomes the host.
- **First-to-Buzz System:** The first buzzer request processed by the server gets the chance to answer.
- **Multiple-Choice Questions:** Five networking-related questions with no time limit.
- **Scoring System:** +100 points for a correct answer and −50 points for an incorrect answer.
- **Attempt Management:** Players who answer incorrectly cannot attempt the same question again, allowing other players to buzz in.
- **Live Scoreboard:** Displays player scores and game updates.
- **Winner Announcement:** Identifies the winner and detects ties.
- **Play Again:** Allows players to restart the quiz.
- **Interactive GUI:** Includes colour-coded player cards, a buzzer indicator, and answer buttons.

## Technologies Used

- Python 3
- TCP Socket Programming (`socket`)
- Multithreading (`threading`)
- JSON for message exchange
- Tkinter for the graphical user interface
- Queue for thread-safe communication with the GUI

No external Python packages are required.

## Project Structure

```text
QuizRush/
│
├── server.py       # TCP server and game logic
├── client.py       # Tkinter GUI and TCP client
├── questions.py    # Quiz questions and correct answers
├── run_host.py     # Starts the server and opens the host GUI
└── README.md       # Project documentation
```

## How to Run

### Requirements
- Python 3 installed on each computer.
- All computers connected to the same Wi-Fi network for LAN multiplayer.

### Starting the Host

1. Open the QuizRush project folder.
2. Open PowerShell or a terminal in that folder.
3. Run:

```bash
py run_host.py
```

This automatically starts the TCP server and opens the host's game window.

4. Enter your player name and connect using `127.0.0.1`.

### Connecting Other Players

1. Extract the QuizRush project folder on the other computer.
2. Open a terminal in that folder.
3. Run:

```bash
py client.py
```

4. Enter a player name.
5. Enter the host computer's IPv4 address in the **Server Address** field.
6. Click **CONNECT** to join the game.

### Playing the Game

1. At least two players must connect.
2. The host clicks **START GAME**.
3. Players press **BUZZ IN** to compete for the chance to answer.
4. The player who gets the buzzer selects an answer from A–D.
5. The host clicks **NEXT QUESTION** to continue.
6. After all five questions, the winner is announced.

### LAN Configuration

To find the host computer's IPv4 address on Windows:

```powershell
ipconfig
```

Look for the IPv4 Address under the Wi-Fi adapter.

Other players must enter this address in their Server Address field. Allow Python through Windows Defender Firewall on private networks if necessary.

**Note:** All computers should be connected to the same local network. The default server port is `5055`.

For macOS/Linux, use `python3` instead of `py` where applicable.

## TCP Message Protocol

QuizRush uses JSON messages separated by newline characters (`\n`) to exchange information between clients and the server.

| Message | Purpose |
|---|---|
| `JOIN` | Registers a new player |
| `START` | Starts the quiz |
| `BUZZ` | Requests the buzzer |
| `ANSWER` | Submits an answer (A–D) |
| `NEXT` | Moves to the next question |

The server sends `WELCOME`, `STATE`, and `ERROR` messages to communicate connection status, game updates, and errors.

Correct answers are revealed only after the round ends.

## Socket Programming Concepts

**Server-side concepts**
- `socket()` – Creates a TCP socket.
- `AF_INET` and `SOCK_STREAM` – Configure IPv4 and TCP communication.
- `setsockopt()` – Allows socket address reuse.
- `bind()` – Assigns an IP address and port.
- `listen()` – Waits for incoming connections.
- `accept()` – Accepts client connections.
- `recv()` and `sendall()` – Receive and transmit data.
- `close()` – Closes a socket connection.

**Client-side concepts**
- `socket()` – Creates a client socket.
- `connect()` – Connects to the server.
- `sendall()` and `recv()` – Exchange messages.
- `close()` – Closes the connection.

**Additional concepts**
- Multithreading handles multiple client connections simultaneously.
- `threading.RLock` protects shared game data and prevents multiple players from winning the buzzer simultaneously.
- A thread-safe queue transfers messages to the Tkinter GUI, keeping GUI updates on the main thread.

## Limitations

- Uses plain TCP communication without encryption or authentication.
- Designed for multiplayer use on a classroom LAN.
- Player scores and game progress are stored in memory and are not permanently saved.

## Team Members

- Farheen Ayesha
- Izhan Khalid
- Laiba Fatima
