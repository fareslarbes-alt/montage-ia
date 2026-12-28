
from flask import Flask, request, jsonify, render_template
from werkzeug.utils import secure_filename
import os
import uuid

app = Flask(__name__, template_folder=".")

app.config["MAX_CONTENT_LENGTH"] = 500 * 1024 * 1024

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


@app.route("/")
def accueil():
    return render_template("index.html")


@app.route("/upload", methods=["POST"])
def upload():
    fichiers = request.files.getlist("videos")

    if not fichiers or all(not f.filename for f in fichiers):
        return jsonify({"erreur": "Aucune vidéo reçue"}), 400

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
        noms.append(nom_final)

    if not noms:
        return jsonify({"erreur": "Aucun fichier valide"}), 400

    return jsonify({
        "message": "Vidéos reçues avec succès !",
        "fichiers": noms
    })


@app.errorhandler(413)
def fichier_trop_volumineux(error):
    return jsonify({
        "erreur": "Vidéo trop volumineuse. Maximum : 500 Mo."
    }), 413


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
