from flask import Flask, render_template, request

from buscador import UMBRAL, buscar, estadisticas
from database import init_db

app = Flask(__name__)
init_db()


@app.route("/")
def inicio():
    consulta = request.args.get("q", "").strip()
    stats = estadisticas()
    contexto = {"consulta": consulta, "stats": stats, "umbral": UMBRAL,
                "buscado": False, "resultado": None}

    if "q" in request.args:  # el formulario fue enviado
        contexto["buscado"] = True
        if consulta:
            contexto["resultado"] = buscar(consulta)
    return render_template("index.html", **contexto)


if __name__ == "__main__":
    app.run(debug=True)
