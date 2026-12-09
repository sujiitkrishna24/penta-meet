const socket = io();

const room = String(window.VCONNECT_ROOM);

const localVideo = document.getElementById("localVideo");
const grid = document.getElementById("videoGrid");

const messages = document.getElementById("chatMessages");
const people = document.getElementById("peopleList");

let localStream = null;
let screenStream = null;

let peers = new Map();

let muted = false;
let cameraOff = false;

// ---------------- CHAT MESSAGE ----------------

function addMessage(name, text, time = "") {
  const div = document.createElement("div");

  div.className = "chat-message";

  const heading = document.createElement("strong");
  heading.textContent = name + " ";

  const small = document.createElement("small");
  small.textContent = time;

  const content = document.createElement("div");
  content.textContent = text;

  div.append(heading, small, content);

  messages.appendChild(div);

  messages.scrollTop = messages.scrollHeight;
}

// ---------------- CAMERA AND MICROPHONE ----------------

async function startCamera() {
  try {
    localStream = await navigator.mediaDevices.getUserMedia({
      video: true,
      audio: true,
    });

    localVideo.srcObject = localStream;
  } catch (error) {
    console.error(error);

    addMessage("System", "Camera or microphone permission denied.");
  }
}

// ---------------- CREATE REMOTE VIDEO ----------------

function addRemoteVideo(id, name) {
  let tile = document.getElementById("tile-" + id);

  if (tile) return tile;

  tile = document.createElement("div");

  tile.className = "video-tile";
  tile.id = "tile-" + id;

  const video = document.createElement("video");

  video.autoplay = true;
  video.playsInline = true;

  const label = document.createElement("span");

  label.textContent = name;

  tile.append(video, label);

  grid.appendChild(tile);

  return tile;
}

// ---------------- WEBRTC CONNECTION ----------------

function createPeer(id, name, initiator) {
  const peer = new RTCPeerConnection({
    iceServers: [
      {
        urls: "stun:stun.l.google.com:19302",
      },
    ],
  });

  peers.set(id, peer);

  if (localStream) {
    localStream.getTracks().forEach((track) => {
      peer.addTrack(track, localStream);
    });
  }

  peer.onicecandidate = (event) => {
    if (event.candidate) {
      socket.emit("webrtc_signal", {
        target: id,

        signal: {
          candidate: event.candidate,
        },
      });
    }
  };

  peer.ontrack = (event) => {
    const tile = addRemoteVideo(id, name);

    tile.querySelector("video").srcObject = event.streams[0];
  };

  peer.onconnectionstatechange = () => {
    if (
      peer.connectionState === "failed" ||
      peer.connectionState === "closed"
    ) {
      peer.close();

      peers.delete(id);

      const tile = document.getElementById("tile-" + id);

      if (tile) tile.remove();
  const row = [...people.children].find((item) => item.textContent.includes(participant.name));
  if (row && !row.textContent.includes("You")) row.remove();
  const count = document.getElementById("participantCount");
  if (count) count.textContent = String(people.children.length);
    }
  };

  if (initiator) {
    peer
      .createOffer()
      .then((offer) => peer.setLocalDescription(offer))
      .then(() => {
        socket.emit("webrtc_signal", {
          target: id,

          signal: {
            description: peer.localDescription,
          },
        });
      });
  }

  return peer;
}

// ---------------- JOIN ROOM ----------------

socket.on("connect", () => {
  socket.emit("join_room", {
    room: room,
  });
});

socket.on("participant_joined", (participant) => {
  addMessage("System", participant.name + " joined the meeting.");

  createPeer(participant.sid, participant.name, true);

  const person = document.createElement("div");

  person.textContent = participant.name;

  people.appendChild(person);
  const count = document.getElementById("participantCount");
  if (count) count.textContent = String(people.children.length);
});

socket.on("participant_left", (participant) => {
  addMessage("System", participant.name + " left the meeting.");

  const peer = peers.get(participant.sid);

  if (peer) peer.close();

  peers.delete(participant.sid);

  const tile = document.getElementById("tile-" + participant.sid);

  if (tile) tile.remove();
  const row = [...people.children].find((item) => item.textContent.includes(participant.name));
  if (row && !row.textContent.includes("You")) row.remove();
  const count = document.getElementById("participantCount");
  if (count) count.textContent = String(people.children.length);
});

// ---------------- WEBRTC SIGNAL ----------------

socket.on("webrtc_signal", async (data) => {
  let peer = peers.get(data.sender);

  if (!peer) {
    peer = createPeer(data.sender, data.name || "Participant", false);
  }

  const signal = data.signal;

  try {
    if (signal.description) {
      await peer.setRemoteDescription(signal.description);

      if (signal.description.type === "offer") {
        const answer = await peer.createAnswer();

        await peer.setLocalDescription(answer);

        socket.emit("webrtc_signal", {
          target: data.sender,

          signal: {
            description: peer.localDescription,
          },
        });
      }
    }

    if (signal.candidate) {
      await peer.addIceCandidate(signal.candidate);
    }
  } catch (error) {
    console.error("WebRTC signaling error:", error);
  }
});

// ---------------- CHAT ----------------

document.getElementById("chatForm").addEventListener("submit", (event) => {
  event.preventDefault();

  const input = document.getElementById("chatInput");

  const text = input.value.trim();

  if (!text) return;

  socket.emit("chat_message", {
    room: room,

    text: text,
  });

  input.value = "";
});

socket.on("chat_message", (message) => {
  addMessage(message.name, message.text, message.time);
});

socket.on("system_message", (message) => {
  addMessage("System", message.text);
});

// ---------------- MUTE / UNMUTE ----------------

document.getElementById("muteBtn").onclick = () => {
  muted = !muted;

  if (localStream) {
    localStream.getAudioTracks().forEach((track) => {
      track.enabled = !muted;
    });
  }

  document.getElementById("muteBtn").textContent = muted
    ? "🔇 Unmute"
    : "🎤 Mute";
};

// ---------------- CAMERA ON / OFF ----------------

document.getElementById("cameraBtn").onclick = () => {
  cameraOff = !cameraOff;

  if (localStream) {
    localStream.getVideoTracks().forEach((track) => {
      track.enabled = !cameraOff;
    });
  }

  document.getElementById("cameraBtn").textContent = cameraOff
    ? "📹 Start video"
    : "📹 Stop video";
};

// ---------------- SCREEN SHARING ----------------

document.getElementById("shareBtn").onclick = async () => {
  try {
    screenStream = await navigator.mediaDevices.getDisplayMedia({
      video: true,
    });

    const screenTrack = screenStream.getVideoTracks()[0];

    for (const peer of peers.values()) {
      const sender = peer
        .getSenders()
        .find((item) => item.track && item.track.kind === "video");

      if (sender) {
        await sender.replaceTrack(screenTrack);
      }
    }

    localVideo.srcObject = screenStream;

    screenTrack.onended = async () => {
      if (!localStream) return;

      localVideo.srcObject = localStream;

      const cameraTrack = localStream.getVideoTracks()[0];

      for (const peer of peers.values()) {
        const sender = peer
          .getSenders()
          .find((item) => item.track && item.track.kind === "video");

        if (sender && cameraTrack) {
          await sender.replaceTrack(cameraTrack);
        }
      }
    };
  } catch (error) {
    console.error(error);
  }
};

// ---------------- RAISE HAND ----------------

document.getElementById("handBtn").onclick = () => {
  addMessage("You", "✋ Raised hand");
};

// ---------------- REACTIONS ----------------

document.getElementById("reactBtn").onclick = () => {
  addMessage("You", "😊 Reacted");
};

// ---------------- LEAVE MEETING ----------------

function leaveMeeting() {
  socket.emit("leave_room", {
    room: room,
  });

  for (const peer of peers.values()) {
    peer.close();
  }

  if (localStream) {
    localStream.getTracks().forEach((track) => track.stop());
  }

  if (screenStream) {
    screenStream.getTracks().forEach((track) => track.stop());
  }

  socket.disconnect();

  window.location.href = "/dashboard";
}

document.getElementById("leaveBtn").onclick = leaveMeeting;

// ---------------- END FOR EVERYONE ----------------

const endButton = document.getElementById("endBtn");

if (endButton) {
  endButton.onclick = async () => {
    if (!confirm("End meeting for everyone?")) return;

    const response = await fetch("/api/meeting/" + room + "/end", {
      method: "POST",
    });

    if (response.ok) {
      leaveMeeting();
    } else {
      alert("Unable to end the meeting.");
    }
  };
}

// ---------------- HOST ENDED MEETING ----------------

socket.on("meeting_ended", () => {
  alert("The host ended this meeting.");

  leaveMeeting();
});

// START CAMERA

startCamera();


function inviteMeeting(title, code) {
  const meetingLink =
    window.location.origin + "/join/" + encodeURIComponent(code);

  const message = `Hello! You are invited to ${title}.
Meeting Code: ${code}
Join Meeting: ${meetingLink}`;

  const whatsappURL = "https://wa.me/?text=" + encodeURIComponent(message);

  window.open(whatsappURL, "_blank");
}


window.addEventListener("beforeunload", () => {
  if (localStream) localStream.getTracks().forEach((track) => track.stop());
  if (screenStream) screenStream.getTracks().forEach((track) => track.stop());
});
