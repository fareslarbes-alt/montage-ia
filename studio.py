import os
import subprocess
import threading
import uuid

import numpy as np
from flask import Blueprint, jsonify, request

from montage import UPLOAD_FOLDER, EXPORT_FOLDER, assembler

studio = Blueprint("studio", __name__)


def analyser(chemin):
    """Trouve le BPM et le premier temps (90 premières secondes)."""
    brut = subprocess.run(
        ["ffmpeg", "-v", "error", "-t", "90", "-i", chemin,
         "-ac", "1", "-ar", "11025", "-f", "f32le", "-"],
        capture_output=True, check=True).stdout
    son = np.frombuffer(brut, dtype=np.float32)
    n = len(son) // 256
    if n < 200:
        raise ValueError("Audio trop court")
    energie = np.sqrt((son[:n * 256].reshape(n, 256) ** 2).mean(axis=1))
    attaques = np.maximum(np.diff(np.log(energie + 1e-4)), 0)
    temps = np.arange(1, n) * 256 / 11025

    meilleur, bpm, z = 0, 120.0, 0j
    for essai in np.arange(70, 180.5, 0.5):
        valeur = np.sum(attaques * np.exp(-2j * np.pi * temps * essai / 60))
        if abs(valeur) > meilleur:
            meilleur, bpm, z = abs(valeur), float(essai), valeur
    periode = 60 / bpm
    debut = float((-np.angle(z) / (2 * np.pi) * periode) % periode)
    return bpm, round(debut, 3)


@studio.route("/audio", methods=["POST"])
def importer_audio():
    fichier = request.files.get("audio")
    if not fichier or not fichier.filename:
        return jsonify({"erreur": "Aucun audio reçu"}), 400
    ext = os.path.splitext(fichier.filename)[1].lower()
    if ext not in (".mp3", ".wav", ".m4a", ".aac"):
        return jsonify({"erreur": "Formats acceptés : mp3, wav, m4a, aac"}), 400
    nom = uuid.uuid4().hex + ext
    chemin = os.path.join(UPLOAD_FOLDER, nom)
    fichier.save(chemin)
    try:
        bpm, debut = analyser(chemin)
    except Exception as erreur:
        print(getattr(erreur, "stderr", erreur), flush=True)
        os.remove(chemin)
        return jsonify({"erreur": "Audio illisible"}), 400
    return jsonify({"audio": nom, "bpm": bpm, "debut": debut})


def monter(data, audio, nom_sortie):
    final = os.path.join(EXPORT_FOLDER, nom_sortie)
    muet = "tmp_" + nom_sortie
    chemin_muet = os.path.join(EXPORT_FOLDER, muet)
    try:
        assembler(data, data["clips"], muet)
        temporaire = os.path.join(EXPORT_FOLDER, "mix_" + nom_sortie)
        subprocess.run(
            ["ffmpeg", "-y", "-i", chemin_muet,
             "-ss", str(float(data.get("debut", 0))), "-i", audio,
             "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac",
             "-shortest", "-movflags", "+faststart", temporaire],
            capture_output=True, check=True)
        os.replace(temporaire, final)
    except Exception as erreur:
        print(getattr(erreur, "stderr", erreur), flush=True)
        open(final + ".erreur", "w").close()
    finally:
        if os.path.exists(chemin_muet):
            os.remove(chemin_muet)


@studio.route("/montage-audio", methods=["POST"])
def montage_audio():
    data = request.get_json(silent=True) or {}
    audio = os.path.join(UPLOAD_FOLDER, os.path.basename(data.get("audio") or ""))
    if not os.path.isfile(audio) or not data.get("clips"):
        return jsonify({"erreur": "Importe les vidéos et l'audio"}), 400
    nom = f"montage_{uuid.uuid4().hex[:8]}.mp4"
    threading.Thread(target=monter, args=(data, audio, nom), daemon=True).start()
    return jsonify({"fichier": nom})


SCRIPT = r"""
(() => {
const boite = document.createElement("div");
boite.innerHTML = `
  <p>Audio</p><input id="audio" type="file" accept="audio/*">
  <textarea id="prompt" rows="3" style="width:100%;padding:11px"
    placeholder="Ex : rapide, cinéma, fondu"></textarea>
  <button id="go">Monter sur l'audio</button>`;
document.querySelector(".timeline").before(boite);
const $ = id => document.getElementById(id);
let piste = null;

$("audio").onchange = async e => {
  const f = new FormData();
  f.append("audio", e.target.files[0]);
  status.textContent = "Analyse de l'audio...";
  piste = null;
  const r = await fetch("/audio", { method: "POST", body: f });
  const j = await r.json();
  if (!r.ok) { status.textContent = j.erreur; return; }
  piste = j;
  $("bpm").value = j.bpm;
  status.textContent = "BPM trouvé : " + j.bpm;
};

function lirePrompt(texte) {
  const t = texte.toLowerCase();
  const n = t.match(/(1|2|4|8)\s*(temps|beats?)/);
  if (n) $("temps").value = n[1];
  else if (/rapide|nerveux|dynamique/.test(t)) $("temps").value = "2";
  else if (/calme|lent|doux/.test(t)) $("temps").value = "8";
  if (/cin[ée]ma/.test(t)) $("look").value = "cinema";
  else if (/chaud/.test(t)) $("look").value = "chaud";
  else if (/noir/.test(t)) $("look").value = "noir";
  if (/fondu/.test(t)) $("fondu").checked = true;
}

$("go").onclick = async () => {
  if (!clips.length || !piste) { alert("Importe les vidéos et l'audio."); return; }
  lirePrompt($("prompt").value);
  $("couper").click();
  $("go").disabled = true;
  try {
    const r = await fetch("/montage-audio", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...reglagesAvances(), audio: piste.audio, debut: piste.debut,
        format: $("format").value, resolution: $("resolution").value, look: $("look").value,
        clips: clips.map(c => ({ video: c.nom, start: c.start, duration: c.duration })) })
    });
    const j = await r.json();
    if (!r.ok) throw new Error(j.erreur);
    for (let i = 1; i <= 300; i++) {
      await new Promise(ok => setTimeout(ok, 3000));
      const e = await fetch("/etat/" + j.fichier).then(x => x.json()).catch(() => ({}));
      if (e.echec) throw new Error("Échec, regarde les logs Render");
      status.textContent = "Montage en cours... " + i * 3 + " s";
      if (e.pret) {
        const a = document.createElement("a");
        a.href = "/download/" + j.fichier;
        a.textContent = "Exporter le montage avec audio";
        exportsContainer.appendChild(a);
        videoPlayer.src = "/apercu/" + j.fichier;
        videoPlayer.dataset.source = "";
        status.textContent = "Montage prêt !";
        return;
      }
    }
    throw new Error("Trop long, essaie en 480p");
  } catch (err) {
    status.textContent = err.message;
  } finally {
    $("go").disabled = false;
  }
};
})();
"""


@studio.route("/studio.js")
def script():
    return SCRIPT, 200, {"Content-Type": "application/javascript; charset=utf-8"}
