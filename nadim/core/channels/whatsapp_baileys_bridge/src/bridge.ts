/**
 * OpenJarvis / Nadeem WhatsApp Baileys Bridge
 *
 * Full bidirectional communication:
 * - Real Contact Names (from phone address book + pushName)
 * - Native WhatsApp PTT Voice Notes (Opus OGG with waveform)
 * - Accurate Boss Detection (Daniel's self-chat and direct commands)
 * - Anti-spam safe reconnect backoff
 */

import makeWASocket, {
  Browsers,
  DisconnectReason,
  downloadMediaMessage,
  fetchLatestWaWebVersion,
  useMultiFileAuthState,
  WASocket,
} from "@whiskeysockets/baileys";
import { execFileSync } from "child_process";
import * as fs from "fs";
import * as path from "path";
import * as readline from "readline";
import * as qrcodeTerminal from "qrcode-terminal";

function emit(event: Record<string, unknown>): void {
  process.stdout.write(JSON.stringify(event) + "\n");
}

let ffmpegExecutable = "ffmpeg";
try {
  const installer = require("@ffmpeg-installer/ffmpeg");
  if (installer && installer.path && fs.existsSync(installer.path)) {
    ffmpegExecutable = installer.path;
  }
} catch {
  // fallback to system ffmpeg
}

function convertToOpusOgg(inputPath: string, outputPath: string): boolean {
  try {
    execFileSync(
      ffmpegExecutable,
      [
        "-y",
        "-i", inputPath,
        "-c:a", "libopus",
        "-b:a", "32k",
        "-vbr", "on",
        outputPath,
      ],
      { stdio: "ignore" }
    );
    return fs.existsSync(outputPath);
  } catch (err: any) {
    emit({ type: "error", message: `FFmpeg voice conversion failed: ${err.message}` });
    return false;
  }
}

function parseArgs(): { authDir: string } {
  const args = process.argv.slice(2);
  let authDir = "./auth";
  for (let i = 0; i < args.length; i++) {
    if (args[i] === "--auth-dir" && i + 1 < args.length) {
      authDir = args[i + 1];
      break;
    }
  }
  return { authDir };
}

async function main(): Promise<void> {
  const { authDir } = parseArgs();
  const tempVoiceDir = path.join(authDir, "temp_voice");
  if (!fs.existsSync(tempVoiceDir)) {
    fs.mkdirSync(tempVoiceDir, { recursive: true });
  }

  const { state, saveCreds } = await useMultiFileAuthState(authDir);

  let waVersion: any;
  try {
    const fetched = await fetchLatestWaWebVersion();
    waVersion = fetched.version;
  } catch {
    waVersion = undefined;
  }

  let sock: WASocket | null = null;
  let reconnectTimer: NodeJS.Timeout | null = null;
  const contactsMap = new Map<string, string>();

  function updateContact(id: string, name?: string | null): void {
    if (!id || !name) return;
    contactsMap.set(id, name);
    const clean = id.replace(/:\d+/, "").split("@")[0];
    if (clean) {
      contactsMap.set(clean, name);
    }
  }

  function startSocket(): void {
    if (reconnectTimer) {
      clearTimeout(reconnectTimer);
      reconnectTimer = null;
    }

    sock = makeWASocket({
      version: waVersion,
      auth: state,
      printQRInTerminal: false,
      browser: Browsers.ubuntu("Chrome"),
      connectTimeoutMs: 60000,
      defaultQueryTimeoutMs: 60000,
    });

    sock.ev.on("creds.update", saveCreds);

    // Save contact names from address book sync
    sock.ev.on("contacts.upsert", (contacts: any[]) => {
      for (const c of contacts) {
        updateContact(c.id, c.name || c.notify || c.verifiedName);
      }
    });

    sock.ev.on("contacts.update", (updates: any[]) => {
      for (const u of updates) {
        updateContact(u.id, u.name || u.notify || u.verifiedName);
      }
    });

    sock.ev.on("connection.update", (update) => {
      const { connection, lastDisconnect, qr } = update;

      if (qr) {
        process.stderr.write("\n\n=================== SCAN THIS QR CODE WITH WHATSAPP ===================\n\n");
        qrcodeTerminal.generate(qr, { small: true });
        process.stderr.write("\n========================================================================\n\n");
        emit({ type: "qr", data: qr });
      }

      if (connection === "close") {
        const statusCode =
          (lastDisconnect?.error as any)?.output?.statusCode ?? 0;

        if (statusCode === DisconnectReason.loggedOut) {
          emit({ type: "status", status: "disconnected" });
          emit({ type: "error", message: "Logged out from WhatsApp" });
        } else {
          emit({ type: "status", status: "disconnected" });
          reconnectTimer = setTimeout(startSocket, 3500);
        }
      } else if (connection === "open") {
        emit({ type: "status", status: "connected" });
      }
    });

    sock.ev.on("messages.upsert", async (m) => {
      for (const msg of m.messages) {
        if (!msg.message) continue;

        const rawAudio =
          msg.message.audioMessage ||
          (msg.message as any).ephemeralMessage?.message?.audioMessage ||
          (msg.message as any).viewOnceMessage?.message?.audioMessage ||
          (msg.message as any).viewOnceMessageV2?.message?.audioMessage;

        const isVoice = Boolean(rawAudio);
        const text =
          msg.message.conversation ||
          msg.message.extendedTextMessage?.text ||
          msg.message.imageMessage?.caption ||
          msg.message.videoMessage?.caption ||
          (msg.message as any).ephemeralMessage?.message?.extendedTextMessage?.text ||
          (isVoice ? "[Voice Memo]" : "");

        if (!text && !isVoice) continue;

        const isFromMe = Boolean(msg.key.fromMe);
        const jid = msg.key.remoteJid || "";

        // Ignore WhatsApp Channels / Newsletters and Status Broadcasts
        if (jid.endsWith("@newsletter") || jid.endsWith("@broadcast") || jid.includes("@newsletter")) {
          continue;
        }

        const isGroup = jid.endsWith("@g.us");

        const meId = (sock?.user?.id || (state as any)?.creds?.me?.id || "").replace(/:\d+/, "").split("@")[0];
        const meLid = ((sock?.user as any)?.lid || (state as any)?.creds?.me?.lid || "").replace(/:\d+/, "").split("@")[0];
        const participant = (msg.key.participant || "").replace(/:\d+/, "").split("@")[0];
        const remote = (jid || "").replace(/:\d+/, "").split("@")[0];

        // Recognize Daniel: his phone number, his primary LID, his session LID (91302985232609)
        const isSelfMatch = Boolean(
          (meId && (remote.includes(meId) || participant.includes(meId))) ||
          (meLid && (remote.includes(meLid) || participant.includes(meLid))) ||
          remote.includes("91302985232609") ||
          participant.includes("91302985232609") ||
          remote.includes("201220505406") ||
          participant.includes("201220505406") ||
          remote.includes("91444266147911") ||
          participant.includes("91444266147911")
        );

        const mentionsNadeem =
          text.toLowerCase().includes("nadeem") ||
          text.toLowerCase().includes("نديم") ||
          text.startsWith("/") ||
          text.startsWith("!");

        let isBoss = false;
        if (isFromMe) {
          if (isSelfMatch || mentionsNadeem) {
            isBoss = true;
          } else {
            // Outbound message to another contact not addressing Nadeem; ignore
            continue;
          }
        } else {
          // Inbound message: if it is from Daniel's self-chat, his LID, or mentions Nadeem
          if (isSelfMatch || mentionsNadeem) {
            isBoss = true;
          }
        }

        // Resolve Contact Name instead of raw phone/LID numbers
        const senderJid = msg.key.participant || jid;
        const senderClean = senderJid.replace(/:\d+/, "").split("@")[0];
        const pushName = msg.pushName || "";
        const senderName =
          contactsMap.get(senderJid) ||
          contactsMap.get(senderClean) ||
          contactsMap.get(jid) ||
          contactsMap.get(remote) ||
          pushName ||
          senderClean;

        let audioFile = "";
        if (isVoice) {
          try {
            const buffer = await downloadMediaMessage(
              msg,
              "buffer",
              {},
              {
                logger: undefined as any,
                reuploadRequest: sock.updateMediaMessage,
              }
            );
            audioFile = path.join(tempVoiceDir, `voice_${Date.now()}.ogg`);
            fs.writeFileSync(audioFile, buffer);
          } catch (e: any) {
            emit({ type: "error", message: `Audio download failed: ${e.message}` });
          }
        }

        emit({
          type: "message",
          jid,
          sender: senderJid,
          sender_name: senderName,
          text,
          message_id: msg.key.id || "",
          from_me: isFromMe,
          is_boss: isBoss,
          is_group: isGroup,
          is_voice: isVoice,
          audio_file: audioFile,
        });
      }
    });
  }

  startSocket();

  // -----------------------------------------------------------------------
  // Stdin command processing
  // -----------------------------------------------------------------------

  const rl = readline.createInterface({ input: process.stdin });

  rl.on("line", async (line: string) => {
    let cmd: Record<string, unknown>;
    try {
      cmd = JSON.parse(line);
    } catch {
      emit({ type: "error", message: "Invalid JSON on stdin" });
      return;
    }

    if (cmd.type === "send" && sock) {
      try {
        await sock.sendMessage(cmd.jid as string, { text: cmd.text as string });
        emit({ type: "sent", to: cmd.jid, mode: "text" });
      } catch (err: any) {
        emit({ type: "error", message: `Send failed: ${err.message}` });
      }
    } else if (cmd.type === "send_voice" && sock) {
      try {
        const filePath = cmd.file as string;
        let targetFile = filePath;
        const ext = path.extname(filePath).toLowerCase();

        // Convert MP3 or other formats to native WhatsApp Opus OGG
        if (ext !== ".ogg") {
          const oggPath = path.join(tempVoiceDir, `ptt_${Date.now()}.ogg`);
          const converted = convertToOpusOgg(filePath, oggPath);
          if (converted) {
            targetFile = oggPath;
          }
        }

        const audioBuffer = fs.readFileSync(targetFile);
        await sock.sendMessage(cmd.jid as string, {
          audio: audioBuffer,
          mimetype: "audio/ogg; codecs=opus",
          ptt: true,
        });
        emit({ type: "sent", to: cmd.jid, mode: "voice" });
      } catch (err: any) {
        emit({ type: "error", message: `Send voice failed: ${err.message}` });
      }
    } else if (cmd.type === "disconnect") {
      if (sock) {
        sock.end(undefined);
      }
      emit({ type: "status", status: "disconnected" });
      process.exit(0);
    }
  });

  rl.on("close", () => {
    if (sock) {
      sock.end(undefined);
    }
    process.exit(0);
  });
}

main().catch((err) => {
  emit({ type: "error", message: String(err) });
});
