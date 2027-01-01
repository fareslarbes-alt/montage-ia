from flask import Flask, request, jsonify, render_template, send_file
from werkzeug.utils import secure_filename
from editor import get_video_info, cut_video
import os
import uuid
from montage import montage
from studio import studio

app = Flask(__name__, template_folder=".")
app.config["MAX_CONTENT_LENGTH"] = 500 * 1024 * 1024
app.register_blueprint(montage)
app.register_blueprint(studio)

UPLOAD_FOLDER = "uploads"
EXPORT_FOLDER = "exports"

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(EXPORT_FOLDER, exist_ok=True)


@app.route("/")
def accueil():
    return render_template("index.html")


@app.route("/upload", methods=["POST"])
def upload():
    fichiers = request.files.getlist("videos")
    noms = []

    for fichier in fichiers:
        if not fichier.filename:
            continue

        nom = secure_filename(fichier.filename)
        if not nom:
            continue

        nom_final = f"{uuid.uuid4().hex}_{nom}"
        chemin = os.path.join(UPLOAD_FOLDER, nom_final)
        fichier.save(chemin)

        try:
            infos = get_video_info(chemin)
            duree = float(infos["format"]["duration"])
        except Exception:
            if os.path.exists(chemin):
                os.remove(chemin)
            continue

        noms.append({
            "nom": nom_final,
            "duree": duree
        })

    if not noms:
        return jsonify({"erreur": "Aucune vidéo valide reçue"}), 400

    return jsonify({
        "message": "Vidéos importées et analysées !",
        "videos": noms
    })


@app.route("/preview/<nom>")
def preview(nom):
    nom = secure_filename(nom)
    chemin = os.path.join(UPLOAD_FOLDER, nom)

    if not os.path.isfile(chemin):
        return jsonify({"erreur": "Vidéo introuvable"}), 404

    return send_file(chemin, conditional=True)


@app.route("/cut", methods=["POST"])
def cut():
    data = request.get_json(silent=True) or {}

    nom = secure_filename(data.get("video", ""))
    debut = data.get("start")
    duree = data.get("duration")

    if not nom or debut is None or duree is None:
        return jsonify({"erreur": "Paramètres manquants"}), 400

    chemin = os.path.join(UPLOAD_FOLDER, nom)

    try:
        debut = float(debut)
        duree = float(duree)

        if debut < 0 or duree <= 0 or duree > 3600:
            raise ValueError("Paramètres invalides")

        sortie = cut_video(chemin, debut, duree)

        return jsonify({
            "message": "Extrait créé !",
            "fichier": os.path.basename(sortie)
        })

    except FileNotFoundError:
        return jsonify({"erreur": "Vidéo introuvable"}), 404
    except Exception as erreur:
        return jsonify({"erreur": str(erreur)}), 400


@app.route("/download/<nom>")
def download(nom):
    nom = secure_filename(nom)
    chemin = os.path.join(EXPORT_FOLDER, nom)

    if not os.path.isfile(chemin):
        return jsonify({"erreur": "Fichier introuvable"}), 404

    return send_file(chemin, as_attachment=True)


@app.errorhandler(413)
def fichier_trop_volumineux(error):
    return jsonify({
        "erreur": "Vidéo trop volumineuse. Maximum : 500 Mo."
    }), 413


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 10000))
    )
