"""Quiz data. The correct answers stay on the server and are never sent to players."""

QUESTIONS = [
    {
        "question": "Which protocol provides reliable communication?",
        "options": {"A": "UDP", "B": "TCP", "C": "IP", "D": "ARP"},
        "answer": "B",
    },
    {
        "question": "Which function accepts a client connection?",
        "options": {"A": "bind()", "B": "connect()", "C": "accept()", "D": "listen()"},
        "answer": "C",
    },
    {
        "question": "Which protocol automatically assigns IP addresses?",
        "options": {"A": "HTTP", "B": "DHCP", "C": "FTP", "D": "SMTP"},
        "answer": "B",
    },
    {
        "question": "Which transport protocol is connectionless?",
        "options": {"A": "TCP", "B": "UDP", "C": "HTTP", "D": "SSH"},
        "answer": "B",
    },
    {
        "question": "Which network layer is responsible for routing?",
        "options": {"A": "Application layer", "B": "Transport layer",
                    "C": "Network layer", "D": "Physical layer"},
        "answer": "C",
    },
]
