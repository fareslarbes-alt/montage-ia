from flask import Flask

app = Flask(__name__)

@app.route("/")
def accueil():
    return "Le serveur de montage tourne."

if __name__ == "__main__":
    app.run()