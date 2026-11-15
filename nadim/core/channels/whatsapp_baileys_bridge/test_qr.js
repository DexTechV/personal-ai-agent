const { default: makeWASocket, useMultiFileAuthState } = require("@whiskeysockets/baileys");
const qrcode = require("qrcode-terminal");
const pino = require("pino");

async function main() {
    console.log("Initializing Baileys socket...");
    const { state, saveCreds } = await useMultiFileAuthState("./scratch_auth");
    const sock = makeWASocket({
        auth: state,
        logger: pino({ level: "silent" }),
        browser: ["Nadeem Assistant", "Chrome", "1.0.0"],
    });

    sock.ev.on("creds.update", saveCreds);
    sock.ev.on("connection.update", (update) => {
        const { connection, qr } = update;
        if (qr) {
            console.log("\n>>> SCAN THIS QR CODE WITH YOUR WHATSAPP APP <<<\n");
            qrcode.generate(qr, { small: true });
        }
        if (connection === "open") {
            console.log("SUCCESS: WhatsApp Connected!");
        }
    });

    // Keep process alive
    setInterval(() => {}, 10000);
}

main().catch(console.error);
