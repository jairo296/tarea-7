import uuid

import redis
from flask import Flask, flash, redirect, render_template, request, url_for

from config import Config, ESTADOS

app = Flask(__name__)
app.config.from_object(Config)

db = redis.Redis(
    host=Config.KEYDB_HOST,
    port=Config.KEYDB_PORT,
    db=Config.KEYDB_DB,
    password=Config.KEYDB_PASSWORD,
    decode_responses=True,
)

INDICE = "libros:ids"  # set con los ids de todos los libros


# ---------- Lógica de datos (KeyDB) ----------
def clave(libro_id):
    return f"libro:{libro_id}"


def obtener_libro(libro_id):
    datos = db.hgetall(clave(libro_id))
    return {"id": libro_id, **datos} if datos else None


def listar_libros(consulta=""):
    libros = [obtener_libro(i) for i in db.smembers(INDICE)]
    libros = [l for l in libros if l]
    if consulta:
        q = consulta.lower()
        libros = [
            l for l in libros
            if q in l["titulo"].lower() or q in l["autor"].lower() or q in l["genero"].lower()
        ]
    return sorted(libros, key=lambda l: l["titulo"].lower())


def es_duplicado(titulo, autor, excluir_id=None):
    for l in listar_libros():
        if l["id"] != excluir_id and l["titulo"].lower() == titulo.lower() and l["autor"].lower() == autor.lower():
            return True
    return False


def validar(form, excluir_id=None):
    datos = {c: form.get(c, "").strip() for c in ("titulo", "autor", "genero", "estado")}
    errores = []
    for campo in ("titulo", "autor", "genero"):
        if not datos[campo]:
            errores.append(f"El campo {campo} es obligatorio.")
    if datos["estado"] not in ESTADOS:
        errores.append("Selecciona un estado de lectura válido.")
    if not errores and es_duplicado(datos["titulo"], datos["autor"], excluir_id):
        errores.append("Ya existe un libro con ese título y autor.")
    return datos, errores


# ---------- Rutas ----------
@app.route("/")
def index():
    return render_template("index.html", libros=listar_libros())


@app.route("/buscar")
def buscar():
    consulta = request.args.get("q", "").strip()
    libros = listar_libros(consulta) if consulta else []
    return render_template("buscar.html", libros=libros, consulta=consulta)


@app.route("/agregar", methods=["GET", "POST"])
def agregar():
    if request.method == "POST":
        datos, errores = validar(request.form)
        if errores:
            for e in errores:
                flash(e, "danger")
            return render_template("form.html", libro=datos, estados=ESTADOS, editando=False)
        libro_id = uuid.uuid4().hex
        db.hset(clave(libro_id), mapping=datos)
        db.sadd(INDICE, libro_id)
        flash(f"«{datos['titulo']}» se agregó a tu biblioteca.", "success")
        return redirect(url_for("index"))
    return render_template("form.html", libro={"estado": ESTADOS[0]}, estados=ESTADOS, editando=False)


@app.route("/editar/<libro_id>", methods=["GET", "POST"])
def editar(libro_id):
    libro = obtener_libro(libro_id)
    if not libro:
        flash("El libro no existe.", "danger")
        return redirect(url_for("index"))
    if request.method == "POST":
        datos, errores = validar(request.form, excluir_id=libro_id)
        if errores:
            for e in errores:
                flash(e, "danger")
            return render_template("form.html", libro={"id": libro_id, **datos}, estados=ESTADOS, editando=True)
        db.hset(clave(libro_id), mapping=datos)
        flash(f"«{datos['titulo']}» se actualizó.", "success")
        return redirect(url_for("index"))
    return render_template("form.html", libro=libro, estados=ESTADOS, editando=True)


@app.route("/eliminar/<libro_id>", methods=["GET", "POST"])
def eliminar(libro_id):
    libro = obtener_libro(libro_id)
    if not libro:
        flash("El libro no existe.", "danger")
        return redirect(url_for("index"))
    if request.method == "POST":
        db.delete(clave(libro_id))
        db.srem(INDICE, libro_id)
        flash(f"«{libro['titulo']}» se eliminó.", "success")
        return redirect(url_for("index"))
    return render_template("confirmar_eliminar.html", libro=libro)


@app.errorhandler(404)
def no_encontrada(_):
    return render_template("404.html"), 404


@app.errorhandler(redis.exceptions.ConnectionError)
def sin_conexion(_):
    return render_template("error.html"), 503


if __name__ == "__main__":
    app.run(debug=True)
