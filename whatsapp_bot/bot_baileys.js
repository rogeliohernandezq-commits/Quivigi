const { default: makeWASocket, useMultiFileAuthState, fetchLatestBaileysVersion, DisconnectReason, downloadMediaMessage } = require('@whiskeysockets/baileys');
const express = require('express');
const pino = require('pino');
const qrcode = require('qrcode-terminal');
const fs = require('fs');
const path = require('path');
const { exec } = require('child_process');

const PORT = 3000;
const AUTH_DIR = path.join(__dirname, 'baileys_auth');
const ESTADO_FILE = path.join(__dirname, 'estado_alarma.txt');
const GRUPO_CACHE = path.join(__dirname, 'grupo_cache.json');
const AUDIO_DIR = '/home/quivigi-rpi/multimarcas/audios';

// ===== CARGA DE CONFIG (mismo config.json que el motor) =====
const CONFIG_PATH = '/home/quivigi-rpi/multimarcas/config.json';
let CFG = {};
try { CFG = JSON.parse(fs.readFileSync(CONFIG_PATH, 'utf8')); }
catch (e) { console.log('AVISO: no se pudo leer config.json:', e.message); }

const GRUPO_DEMO = (CFG.alerta && CFG.alerta.grupo_whatsapp) || 'Demo Quidata';

// Bloque de audio (con defaults seguros si el config no lo trae)
const AUDIO = CFG.audio || {};
const SALIDA = AUDIO.salida || 'jack';               // 'jack' o 'altavoz_ip'
const AUDIOS_JACK = AUDIO.audios_jack || { A1: 'disuasion1.wav', A2: 'disuasion2.wav', A3: 'disuasion3.wav' };
const ALT = AUDIO.altavoz_ip || {};
const ALT_AUDIOS = ALT.audios || {};

// ===== FUNCIONES DE AUDIO =====
// Reproduce por ALTAVOZ IP (ISAPI). id = customAudioID en el altavoz.
function altavozPlay(id) {
  const url = `http://${ALT.ip}/ISAPI/AccessControl/EventCardLinkageCfg/CustomAudio/${id}/play?format=json`;
  const body = `{"CustomAudioPlay":{"audioID":${id}}}`;
  const cmd = `curl -s --digest -X PUT -u ${ALT.user}:${ALT.pass} "${url}" -H "Content-Type: application/json" -d '${body}' --max-time 10`;
  exec(cmd, (err) => { if (err) console.log('err altavoz play:', err.message); });
}
function altavozStop(id) {
  const url = `http://${ALT.ip}/ISAPI/AccessControl/EventCardLinkageCfg/CustomAudio/${id}/stop?format=json`;
  const body = `{"CustomAudioPlay":{"audioID":${id}}}`;
  const cmd = `curl -s --digest -X PUT -u ${ALT.user}:${ALT.pass} "${url}" -H "Content-Type: application/json" -d '${body}' --max-time 10`;
  exec(cmd, (err) => { if (err) console.log('err altavoz stop:', err.message); });
}
// Reproduce por JACK (aplay).
function jackPlay(archivo) {
  exec('aplay ' + AUDIO_DIR + '/' + archivo, (err) => { if (err) console.log('err aplay:', err.message); });
}

// Dispara el comando de disuasion segun la salida configurada.
// Devuelve un texto para responder en WhatsApp, o null si el comando no aplica.
function reproducirComando(cmd, quien) {
  if (SALIDA === 'altavoz_ip') {
    const id = ALT_AUDIOS[cmd];
    if (id === undefined) return null;   // ese comando no esta mapeado
    altavozPlay(id);
    return '📢 *' + quien + '* reprodujo ' + cmd + ' en el altavoz IP';
  } else {
    // modo jack: solo A1/A2/A3 (P/PS no aplican en jack)
    if (cmd === 'P' || cmd === 'PS') return null;
    const archivo = AUDIOS_JACK[cmd];
    if (!archivo) return null;
    jackPlay(archivo);
    return '🔊 *' + quien + '* reprodujo ' + cmd + ' en el sitio';
  }
}

let sock = null;
let ready = false;
let grupos = {};
let gruposCargados = false;

function leerEstado() {
  try { return (fs.readFileSync(ESTADO_FILE, 'utf8').trim() || 'DESARMADA'); }
  catch { return 'DESARMADA'; }
}
function guardarEstado(e) { try { fs.writeFileSync(ESTADO_FILE, e); } catch {} }

function nombreDe(msg) {
  return msg.pushName || (msg.key.participant || '').split('@')[0] || 'Alguien';
}

function leerCacheGrupos() {
  try { return JSON.parse(fs.readFileSync(GRUPO_CACHE, 'utf8')); }
  catch { return null; }
}
function guardarCacheGrupos(g) {
  try { fs.writeFileSync(GRUPO_CACHE, JSON.stringify(g, null, 2)); } catch {}
}

async function cargarGrupos() {
  if (gruposCargados && Object.keys(grupos).length) return;

  const cache = leerCacheGrupos();
  if (cache && Object.keys(cache).length) {
    grupos = cache;
    gruposCargados = true;
    console.log('Grupos cargados desde cache:', Object.keys(grupos).join(' | '));
    return;
  }

  await new Promise(r => setTimeout(r, 4000));
  try {
    const all = await sock.groupFetchAllParticipating();
    grupos = {};
    for (const jid in all) grupos[all[jid].subject] = jid;
    gruposCargados = true;
    guardarCacheGrupos(grupos);
    console.log('Grupos visibles (guardados en cache):', Object.keys(grupos).join(' | ') || '(ninguno)');
  } catch (e) {
    console.log('Error cargando grupos:', e.message);
  }
}

async function iniciarBot() {
  const { state, saveCreds } = await useMultiFileAuthState(AUTH_DIR);
  const { version } = await fetchLatestBaileysVersion();
  sock = makeWASocket({ version, auth: state, logger: pino({ level: 'silent' }), browser: [GRUPO_DEMO, 'Chrome', '1.0'] });

  sock.ev.on('creds.update', saveCreds);

  sock.ev.on('connection.update', async (u) => {
    const { connection, lastDisconnect, qr } = u;
    if (qr) { console.log('\n===== ESCANEA ESTE QR CON WHATSAPP ====='); qrcode.generate(qr, { small: true }); }
    if (connection === 'open') {
      ready = true;
      console.log('\n===== BOT LISTO Y CONECTADO (Baileys) | salida de audio:', SALIDA, '=====');
      await cargarGrupos();
    }
    if (connection === 'close') {
      ready = false;
      const code = lastDisconnect && lastDisconnect.error && lastDisconnect.error.output && lastDisconnect.error.output.statusCode;
      const logout = code === DisconnectReason.loggedOut;
      const rateLimit = code === 440;
      const espera = rateLimit ? 60000 : 3000;
      console.log('Conexion cerrada. code=', code, '| reconectar=', !logout, rateLimit ? '| rate-limit: espero 60s' : '');
      if (!logout) setTimeout(iniciarBot, espera);
    }
  });

  sock.ev.on('messages.upsert', async (m) => {
    try {
      const msg = m.messages[0];
      if (!msg || !msg.message || msg.key.fromMe) return;
      const jid = msg.key.remoteJid;
      if (grupos[GRUPO_DEMO] && jid !== grupos[GRUPO_DEMO]) return;

      const quien = nombreDe(msg);

      // ===== NOTA DE VOZ -> siempre por el jack =====
      const audioMsg = msg.message.audioMessage;
      if (audioMsg) {
        try {
          console.log('Nota de voz recibida, descargando...');
          const buffer = await downloadMediaMessage(msg, 'buffer', {});
          const ogg = '/tmp/nota_voz.ogg';
          const wav = '/tmp/nota_voz.wav';
          fs.writeFileSync(ogg, buffer);
          exec(`ffmpeg -y -i ${ogg} ${wav}`, (err) => {
            if (err) { console.log('err ffmpeg:', err.message); return; }
            exec(`aplay ${wav}`, (e2) => {
              if (e2) console.log('err aplay:', e2.message);
              else console.log('Nota de voz reproducida en el sitio');
            });
          });
          await sock.sendMessage(jid, { text: '🔊 Nota de voz de *' + quien + '* reproducida en el sitio' });
        } catch (e) { console.log('err nota voz:', e.message); }
        return;
      }
      // ===== FIN NOTA DE VOZ =====

      const texto = (msg.message.conversation || (msg.message.extendedTextMessage && msg.message.extendedTextMessage.text) || '').trim().toUpperCase();
      if (!texto) return;
      const responder = (t) => sock.sendMessage(jid, { text: t });

      if (['ARMAR','ARMADA','A'].includes(texto)) { guardarEstado('ARMADA'); await responder('✅ Alarma ARMADA por *' + quien + '*'); }
      else if (['DESARMAR','DESARMADA','D'].includes(texto)) { guardarEstado('DESARMADA'); await responder('⛔ Alarma DESARMADA por *' + quien + '*'); }
      else if (texto === 'ESTADO' || texto === 'E') { await responder('ℹ️ Estado: ' + leerEstado()); }
      // ===== COMANDOS DE AUDIO (segun salida configurada) =====
      else if (['P','PS','A1','A2','A3'].includes(texto)) {
        const resp = reproducirComando(texto, quien);
        if (resp) await responder(resp);
        else await responder('⚠️ El comando ' + texto + ' no está disponible en esta configuración');
      }
      // PX solo aplica en altavoz_ip
      else if (texto === 'PX') {
        if (SALIDA === 'altavoz_ip' && ALT_AUDIOS['P'] !== undefined) { altavozStop(ALT_AUDIOS['P']); await responder('🔇 *' + quien + '* detuvo el audio del altavoz'); }
        else await responder('⚠️ El comando PX no está disponible en esta configuración');
      }
    } catch (e) { console.log('err upsert', e.message); }
  });
}

const app = express();
app.use(express.json());
app.get('/status', (req, res) => res.json({ ready }));
app.get('/grupos', (req, res) => res.json(Object.keys(grupos).map(k => ({ nombre: k, id: grupos[k] }))));
app.post('/enviar-alerta', async (req, res) => {
  try {
    const { destino, mensaje, videoPath } = req.body;
    if (!ready) return res.status(503).json({ ok: false, error: 'bot no listo' });
    const jid = grupos[destino] || destino;
    if (!jid) return res.status(404).json({ ok: false, error: 'destino no encontrado' });
    if (videoPath && fs.existsSync(videoPath)) {
      await sock.sendMessage(jid, { video: fs.readFileSync(videoPath), caption: mensaje || '', mimetype: 'video/mp4' });
    } else {
      await sock.sendMessage(jid, { text: mensaje || '(sin mensaje)' });
    }
    res.json({ ok: true });
  } catch (e) { console.log('err enviar', e.message); res.status(500).json({ ok: false, error: e.message }); }
});
app.listen(PORT, () => console.log('API HTTP en http://localhost:' + PORT));

iniciarBot();
