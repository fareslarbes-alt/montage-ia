import os
import subprocess
import tempfile
import uuid

from flask import Blueprint, jsonify, request, send_file
from werkzeug.utils import secure_filename

montage = Blueprint("montage", __name__)

UPLOAD_FOLDER = "uploads"
EXPORT_FOLDER = "exports"


# Étalonnage des couleurs (filtres ffmpeg)
LOOKS = {
    "auto": "normalize=smoothing=0:independence=0:strength=0.6,eq=saturation=1.12",
    "cinema": "eq=contrast=1.12:saturation=1.05,colorbalance=rs=-0.08:bs=0.1:rh=0.1:bh=-0.08",
    "chaud": "eq=saturation=1.15,colorbalance=rm=0.08:bm=-0.08",
    "noir": "hue=s=0,eq=contrast=1.2",
    "aucun": "null",
}


# Formats (largeur, hauteur) et résolutions (petit côté, en pixels)
FORMATS = {"9:16": (9, 16), "16:9": (16, 9), "4:3": (4, 3), "1:1": (1, 1), "4:5": (4, 5)}
RESOLUTIONS = {"480": 480, "720": 720, "1080": 1080}


def taille(format_image, resolution):
    l, h = FORMATS.get(format_image, (9, 16))
    petit = RESOLUTIONS.get(resolution, 720)
    # ffmpeg veut des dimensions paires
    return (round(petit * l / min(l, h) / 2) * 2,
            round(petit * h / min(l, h) / 2) * 2)


def a_du_son(chemin):
    resultat = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a",
         "-show_entries", "stream=index", "-of", "csv=p=0", chemin],
        capture_output=True, text=True, check=True)
    return bool(resultat.stdout.strip())


def preparer(source, debut, duree, sortie, look, dimensions):
    """Met chaque clip au même format (taille choisie, 30 i/s, stéréo)."""
    l, h = dimensions
    commande = ["ffmpeg", "-y", "-ss", str(debut), "-t", str(duree), "-i", source]

    if a_du_son(source):
        son = "0:a:0"
    else:
        commande += ["-f", "lavfi", "-t", str(duree),
                     "-i", "anullsrc=r=44100:cl=stereo"]
        son = "1:a:0"

    commande += [
        "-map", "0:v:0", "-map", son,
        "-vf", LOOKS.get(look, "null") + f",scale={l}:{h}:force_original_aspect_ratio=decrease,"
               f"pad={l}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30",
        "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
        "-c:a", "pcm_s16le", "-ar", "44100", "-ac", "2",
        "-shortest", sortie,
    ]
    subprocess.run(commande, capture_output=True, check=True)


@montage.route("/montage", methods=["POST"])
def creer_montage():
    data = request.get_json(silent=True) or {}
    clips = data.get("clips", [])
    look = data.get("look", "auto")
    dimensions = taille(data.get("format"), data.get("resolution"))
    if not clips:
        return jsonify({"erreur": "Aucun clip dans la timeline"}), 400

    try:
        with tempfile.TemporaryDirectory() as dossier:
            morceaux = []

            for i, clip in enumerate(clips):
                nom = secure_filename(clip.get("video", ""))
                source = os.path.join(UPLOAD_FOLDER, nom)
                if not os.path.isfile(source):
                    return jsonify({"erreur": "Vidéo introuvable, réimporte-la"}), 404

                morceau = os.path.join(dossier, f"{i}.mkv")
                preparer(source, float(clip["start"]), float(clip["duration"]), morceau, look, dimensions)
                morceaux.append(morceau)

            liste = os.path.join(dossier, "liste.txt")
            with open(liste, "w") as f:
                f.writelines(f"file '{m}'\n" for m in morceaux)

            nom_sortie = f"montage_{uuid.uuid4().hex[:8]}.mp4"
            subprocess.run(
                ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", liste,
                 "-c:v", "copy", "-c:a", "aac", os.path.join(EXPORT_FOLDER, nom_sortie)],
                capture_output=True, check=True)

        return jsonify({"fichier": nom_sortie})

    except Exception as erreur:
        print(getattr(erreur, "stderr", erreur))
        return jsonify({"erreur": "Le montage a échoué, regarde les logs Render"}), 500


SCRIPT = r"""
const bouton = document.createElement("button");
bouton.textContent = "Créer le montage";
document.querySelector(".timeline").after(bouton);

bouton.onclick = async () => {
    if (!clips.length) { status.textContent = "Importe des vidéos d'abord."; return; }
    const bpm = document.getElementById("bpm").value;
    if (bpm) {
        const reglage = Number(bpm) + "/" + document.getElementById("temps").value;
        if (zone.dataset.reglage !== reglage || !clips.some(c => c.source)) {
            zone.dataset.reglage = "";
            document.getElementById("couper").click();
            if (zone.dataset.reglage !== reglage) return;
        }
    }
    bouton.disabled = true;
    bouton.textContent = "Montage en cours...";
    try {
        const reponse = await fetch("/montage", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ format: document.getElementById("format").value, resolution: document.getElementById("resolution").value, look: document.getElementById("look").value, clips: clips.map(c =>
                ({ video: c.nom, start: c.start, duration: c.duration })) })
        });
        const resultat = await reponse.json();
        if (!reponse.ok) throw new Error(resultat.erreur);

        const lien = document.createElement("a");
        lien.href = "/download/" + encodeURIComponent(resultat.fichier);
        lien.textContent = "Exporter le montage";
        exportsContainer.appendChild(lien);
        bouton.textContent = "Créer le montage";
        videoPlayer.pause();
        videoPlayer.src = "/apercu/" + encodeURIComponent(resultat.fichier);
        videoPlayer.dataset.source = "";
        playerName.textContent = "Aperçu du montage (le lien Exporter est en bas)";
        videoPlayer.scrollIntoView({ behavior: "smooth" });
    } catch (erreur) {
        alert(erreur.message || "Le montage a échoué.");
        bouton.textContent = "Créer le montage";
    } finally {
        bouton.disabled = false;
    }
};

// Découpage au rythme : on tape le BPM, les clips sont coupés et alternés
const zone = document.createElement("div");
zone.innerHTML = `
    <input id="bpm" type="number" min="40" max="240" placeholder="BPM" style="width:90px;padding:11px">
    <select id="temps" style="padding:11px">
        <option value="1">coupe à chaque temps</option>
        <option value="2">tous les 2 temps</option>
        <option value="4" selected>tous les 4 temps</option>
        <option value="8">tous les 8 temps</option>
    </select>
    <select id="look" style="padding:11px">
        <option value="auto">couleurs automatiques</option>
        <option value="cinema">cinéma</option>
        <option value="chaud">chaud</option>
        <option value="noir">noir et blanc</option>
        <option value="aucun">sans retouche</option>
    </select>
    <select id="format" style="padding:11px">
        <option>9:16</option><option>16:9</option><option>4:3</option>
        <option>1:1</option><option>4:5</option>
    </select>
    <select id="resolution" style="padding:11px">
        <option value="480">480p</option>
        <option value="720" selected>720p</option>
        <option value="1080">1080p</option>
    </select>
    <button id="couper">Couper au BPM</button>`;
bouton.before(zone);

document.getElementById("couper").onclick = () => {
    const bpm = Number(document.getElementById("bpm").value);
    if (!(bpm >= 40 && bpm <= 240)) { alert("Tape un BPM entre 40 et 240."); return; }
    const longueur = 60 / bpm * Number(document.getElementById("temps").value);

    // Toujours repartir des vidéos entières, même si on change de BPM
    const sources = [...new Set(clips.map(c => c.source || c))];
    const positions = sources.map(() => 0);
    const morceaux = [];
    let ajoute = true;

    while (ajoute && morceaux.length < 120) {
        ajoute = false;
        sources.forEach((s, i) => {
            const n = morceaux.length;
            // Compte en images (30 i/s) pour ne pas décaler du rythme
            const duree = (Math.round((n + 1) * longueur * 30) - Math.round(n * longueur * 30)) / 30;
            if (n >= 120 || positions[i] + duree > s.duree) return;
            morceaux.push({ ...s, id: createId(), source: s, start: positions[i], duration: duree });
            positions[i] += duree;
            ajoute = true;
        });
    }

    if (!morceaux.length) { alert("Vidéos trop courtes pour ce réglage."); return; }
    clips = morceaux;
    zone.dataset.reglage = bpm + "/" + document.getElementById("temps").value;
    selectedId = null;
    renderTimeline();
    status.textContent = morceaux.length + " coupes prêtes. Appuie sur Créer le montage.";
    selectClip(clips[0].id);
};

// Cache le long code devant le nom des vidéos
const nettoyer = () => {
    const marche = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (marche.nextNode()) {
        const noeud = marche.currentNode;
        const propre = noeud.nodeValue.replace(/\b[0-9a-f]{32}_/g, "");
        if (propre !== noeud.nodeValue) noeud.nodeValue = propre;
    }
};
new MutationObserver(nettoyer).observe(document.body,
    { childList: true, subtree: true, characterData: true });
"""


@montage.route("/montage.js")
def script():
    return SCRIPT, 200, {"Content-Type": "application/javascript; charset=utf-8"}


@montage.route("/apercu/<nom>")
def apercu(nom):
    chemin = os.path.join(EXPORT_FOLDER, secure_filename(nom))
    if not os.path.isfile(chemin):
        return jsonify({"erreur": "Montage introuvable"}), 404
    return send_file(os.path.abspath(chemin), conditional=True)
