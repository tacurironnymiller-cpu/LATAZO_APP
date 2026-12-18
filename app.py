
import os
import sqlite3
import secrets

from flask import (
    Flask, render_template, request,
    redirect, url_for, session, flash
)

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

app = Flask(__name__)

# Clave secreta: configurar SECRET_KEY en el servidor
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)

DATABASE = "latazo.db"


# -------------------------
# CONEXIÓN A BASE DE DATOS
# -------------------------

def conectar():
    conexion = sqlite3.connect(DATABASE)
    conexion.row_factory = sqlite3.Row
    return conexion


# -------------------------
# CREAR BASE DE DATOS
# -------------------------

def crear_base_datos():
    conexion = conectar()

    conexion.execute("""
        CREATE TABLE IF NOT EXISTS clientes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL,
            celular TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL,
            compras INTEGER NOT NULL DEFAULT 0
        )
    """)

    conexion.execute("""
        CREATE TABLE IF NOT EXISTS administradores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            usuario TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL
        )
    """)

    conexion.execute("""
        CREATE TABLE IF NOT EXISTS compras (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cliente_id INTEGER NOT NULL,
            fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            ciclo INTEGER NOT NULL,
            estado TEXT NOT NULL DEFAULT 'confirmada',
            FOREIGN KEY (cliente_id) REFERENCES clientes(id)
        )
    """)

    conexion.execute("""
        CREATE TABLE IF NOT EXISTS cupones (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cliente_id INTEGER NOT NULL,
            codigo TEXT NOT NULL UNIQUE,
            estado TEXT NOT NULL DEFAULT 'disponible',
            fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            fecha_canje TIMESTAMP,
            FOREIGN KEY (cliente_id) REFERENCES clientes(id)
        )
    """)

    conexion.commit()
    conexion.close()


# -------------------------
# PÁGINA PRINCIPAL
# -------------------------

@app.route("/")
def inicio():
    return render_template("index.html")


# -------------------------
# REGISTRO DE CLIENTES
# -------------------------

@app.route("/registro", methods=["GET", "POST"])
def registro():

    if request.method == "POST":

        nombre = request.form["nombre"].strip()
        celular = request.form["celular"].strip()
        password = request.form["password"]

        if not nombre or not celular or not password:
            flash("Completa todos los campos.")
            return redirect(url_for("registro"))

        if len(password) < 8:
            flash("La contraseña debe tener al menos 8 caracteres.")
            return redirect(url_for("registro"))

        conexion = conectar()

        try:
            conexion.execute("""
                INSERT INTO clientes
                (nombre, celular, password)
                VALUES (?, ?, ?)
            """, (
                nombre,
                celular,
                generate_password_hash(password)
            ))

            conexion.commit()
            flash("Cuenta creada correctamente.")
            return redirect(url_for("login"))

        except sqlite3.IntegrityError:
            flash("Este celular ya está registrado.")

        finally:
            conexion.close()

    return render_template("registro.html")


# -------------------------
# INICIO DE SESIÓN CLIENTE
# -------------------------

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        celular = request.form["celular"].strip()
        password = request.form["password"]

        conexion = conectar()

        cliente = conexion.execute("""
            SELECT * FROM clientes
            WHERE celular = ?
        """, (celular,)).fetchone()

        conexion.close()

        if cliente and check_password_hash(
            cliente["password"], password
        ):
            session.clear()
            session["cliente_id"] = cliente["id"]
            return redirect(url_for("mi_cuenta"))

        flash("Celular o contraseña incorrectos.")

    return render_template("login.html")


# -------------------------
# CUENTA DEL CLIENTE
# -------------------------

@app.route("/mi-cuenta")
def mi_cuenta():

    if "cliente_id" not in session:
        return redirect(url_for("login"))

    conexion = conectar()

    cliente = conexion.execute("""
        SELECT * FROM clientes
        WHERE id = ?
    """, (session["cliente_id"],)).fetchone()

    conexion.close()

    if cliente is None:
        session.clear()
        return redirect(url_for("login"))

    return render_template("cuenta.html", cliente=cliente)


# -------------------------
# CERRAR SESIÓN CLIENTE
# -------------------------

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("inicio"))


# -------------------------
# LOGIN ADMINISTRADOR
# -------------------------

@app.route("/admin")
def admin_inicio():
    return redirect(url_for("admin_login"))


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():

    if request.method == "POST":

        usuario = request.form["usuario"].strip()
        password = request.form["password"]

        conexion = conectar()

        admin = conexion.execute("""
            SELECT * FROM administradores
            WHERE usuario = ?
        """, (usuario,)).fetchone()

        conexion.close()

        if admin and check_password_hash(
            admin["password"], password
        ):
            session.clear()
            session["admin_id"] = admin["id"]
            return redirect(url_for("admin_panel"))

        flash("Usuario o contraseña incorrectos.")

    return render_template("admin_login.html")


# -------------------------
# PANEL ADMINISTRATIVO
# -------------------------

@app.route("/admin/panel")
def admin_panel():

    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    conexion = conectar()

    clientes = conexion.execute("""
        SELECT id, nombre, celular, compras
        FROM clientes
        ORDER BY id DESC
    """).fetchall()

    total_clientes = conexion.execute("""
        SELECT COUNT(*) FROM clientes
    """).fetchone()[0]

    conexion.close()

    return render_template(
        "admin_dashboard.html",
        clientes=clientes,
        total_clientes=total_clientes
    )


# -------------------------
# CONFIRMAR COMPRA
# -------------------------

@app.route(
    "/admin/confirmar-compra/<int:cliente_id>",
    methods=["POST"]
)
def confirmar_compra(cliente_id):

    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    conexion = conectar()

    try:

        cliente = conexion.execute("""
            SELECT id FROM clientes
            WHERE id = ?
        """, (cliente_id,)).fetchone()

        if cliente is None:
            flash("El cliente no existe.")
            return redirect(url_for("admin_panel"))

        cupon_disponible = conexion.execute("""
            SELECT id FROM cupones
            WHERE cliente_id = ?
            AND estado = 'disponible'
        """, (cliente_id,)).fetchone()

        if cupon_disponible:
            flash("Este cliente tiene un cupón gratis pendiente de canjear.")
            return redirect(url_for("admin_panel"))

        total_cupones = conexion.execute("""
            SELECT COUNT(*) FROM cupones
            WHERE cliente_id = ?
        """, (cliente_id,)).fetchone()[0]

        ciclo = total_cupones + 1

        compras_ciclo = conexion.execute("""
            SELECT COUNT(*) FROM compras
            WHERE cliente_id = ?
            AND ciclo = ?
        """, (cliente_id, ciclo)).fetchone()[0]

        if compras_ciclo >= 3:
            flash("Este ciclo ya completó las tres compras.")
            return redirect(url_for("admin_panel"))

        conexion.execute("""
            INSERT INTO compras
            (cliente_id, ciclo, estado)
            VALUES (?, ?, 'confirmada')
        """, (cliente_id, ciclo))

        compras_ciclo += 1

        if compras_ciclo == 3:

            codigo = "LATAZO-" + secrets.token_hex(4).upper()

            conexion.execute("""
                INSERT INTO cupones
                (cliente_id, codigo, estado)
                VALUES (?, ?, 'disponible')
            """, (cliente_id, codigo))

            flash("¡Tercera compra confirmada! Se generó un cupón gratis.")

        else:
            flash(
                f"Compra confirmada. "
                f"El cliente lleva {compras_ciclo}/3."
            )

        conexion.commit()

    except Exception:
        conexion.rollback()
        flash("Ocurrió un error al confirmar la compra.")
        raise

    finally:
        conexion.close()

    return redirect(url_for("admin_panel"))


# -------------------------
# CERRAR SESIÓN ADMINISTRADOR
# -------------------------

@app.route("/admin/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("admin_login"))


# -------------------------
# INICIAR APLICACIÓN
# -------------------------

if __name__ == "__main__":
    crear_base_datos()
    app.run(
        debug=os.environ.get("FLASK_DEBUG") == "1"
    )
