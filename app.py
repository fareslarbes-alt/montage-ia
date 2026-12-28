from flask import Flask, request, jsonify
import os

app = Flask(__name__)

@app.route("/")
def accueil():
    return "Le serveur de montage tourne."

@app.route("/upload", methods=["POST"])
def upload():
    fichiers = request.files.getlist("videos")
    if not fichiers:
        return jsonify({"erreur": "Aucune vidéo reçue"}), 400
    os.makedirs("uploads", exist_ok=True)
    noms = []
    for f in fichiers:
        f.save(os.path.join("uploads", f.filename))
        noms.append(f.filename)
    return jsonify({"message": "Vidéos reçues", "fichiers": noms})

if __name__ == "__main__":
    app.run()