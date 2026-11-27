
from pathlib import Path
import json
import os
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone

import joblib
import pandas as pd
import numpy as np
from flask import (
    Flask,
    jsonify,
    render_template,
    request,
    send_from_directory,
    redirect,
    url_for,
    session,
)
from werkzeug.security import generate_password_hash, check_password_hash

ROOT = Path(__file__).resolve().parent
MODEL_PATH = ROOT / "model.joblib"
METRICS_PATH = ROOT / "model_metrics.json"
DB_PATH = ROOT / "astra_users.db"
DATASET_PATH = ROOT / "datasets" / "train.csv"

SECRET_KEY = os.environ.get(
    "ASTRA_SECRET_KEY",
    "change-this-development-secret-before-deployment",
)

app = Flask(__name__)
app.secret_key = SECRET_KEY
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)


# ---------------- DATABASE ----------------

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS password_resets (
                email TEXT PRIMARY KEY COLLATE NOCASE,
                token_hash TEXT NOT NULL,
                expires_at TEXT NOT NULL
            )
        """)


init_db()


# ---------------- MODEL ----------------

def load_artifacts():
    if not MODEL_PATH.exists():
        return None, {}

    bundle = joblib.load(MODEL_PATH)

    metrics = (
        json.loads(METRICS_PATH.read_text(encoding="utf-8"))
        if METRICS_PATH.exists()
        else {}
    )

    return bundle, metrics


# ---------------- AUTH HELPERS ----------------

def login_required_page():
    return redirect(url_for("login_page", next=request.path))


def api_login_required():
    return jsonify({
        "error": "Please sign in to continue.",
        "login_required": True,
    }), 401


# ---------------- LOGIN PAGES ----------------

@app.get("/")
def login_page():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))

    return render_template("login.html")


@app.get("/register")
def register_page():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))

    return render_template("register.html")


@app.get("/forgot-password")
def forgot_password_page():
    return render_template("forgot_password.html")


@app.get("/reset-password")
def reset_password_page():
    return render_template("reset_password.html")


# ---------------- REGISTER ----------------

@app.post("/api/auth/register")
def register():
    data = request.get_json(silent=True) or {}

    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    confirm = str(data.get("confirm_password", ""))

    if not email or "@" not in email or "." not in email.rsplit("@", 1)[-1]:
        return jsonify({"error": "Enter a valid email address."}), 400

    if len(password) < 8:
        return jsonify({
            "error": "Password must be at least 8 characters."
        }), 400

    if password != confirm:
        return jsonify({"error": "Passwords do not match."}), 400

    try:
        with get_db() as conn:
            cur = conn.execute(
                """
                INSERT INTO users (email, password_hash, created_at)
                VALUES (?, ?, ?)
                """,
                (
                    email,
                    generate_password_hash(password),
                    datetime.now(timezone.utc).isoformat(),
                ),
            )
            user_id = cur.lastrowid

    except sqlite3.IntegrityError:
        return jsonify({
            "error": "An account with this email already exists."
        }), 409

    session["user_id"] = user_id
    session["user_email"] = email

    return jsonify({
        "message": "Account created.",
        "redirect": url_for("dashboard"),
    })


# ---------------- LOGIN ----------------

@app.post("/api/auth/login")
def login():
    data = request.get_json(silent=True) or {}

    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))

    with get_db() as conn:
        user = conn.execute(
            """
            SELECT id, email, password_hash
            FROM users
            WHERE email = ?
            """,
            (email,),
        ).fetchone()

    if not user or not check_password_hash(
        user["password_hash"], password
    ):
        return jsonify({
            "error": "Email or password is incorrect."
        }), 401

    session.clear()
    session["user_id"] = user["id"]
    session["user_email"] = user["email"]

    return jsonify({
        "message": "Signed in.",
        "redirect": url_for("dashboard"),
    })


# ---------------- FORGOT PASSWORD ----------------

@app.post("/api/auth/forgot-password")
def forgot_password():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()

    with get_db() as conn:
        user = conn.execute(
            "SELECT email FROM users WHERE email = ?",
            (email,),
        ).fetchone()

        if user:
            token = secrets.token_urlsafe(32)
            token_hash = generate_password_hash(token)

            expires = (
                datetime.now(timezone.utc) + timedelta(minutes=20)
            ).isoformat()

            conn.execute(
                """
                INSERT INTO password_resets
                    (email, token_hash, expires_at)
                VALUES (?, ?, ?)
                ON CONFLICT(email) DO UPDATE SET
                    token_hash=excluded.token_hash,
                    expires_at=excluded.expires_at
                """,
                (email, token_hash, expires),
            )

            print(
                f"\n[ASTRA DEV PASSWORD RESET]\n"
                f"Email: {email}\n"
                f"Token: {token}\n"
                f"Open /reset-password and enter this token.\n"
                f"Expires in 20 minutes.\n"
            )

    return jsonify({
        "message": (
            "If an account exists for that email, reset instructions "
            "have been generated. For this local demo, check the "
            "Flask terminal."
        )
    })


# ---------------- RESET PASSWORD ----------------

@app.post("/api/auth/reset-password")
def reset_password():
    data = request.get_json(silent=True) or {}

    email = str(data.get("email", "")).strip().lower()
    token = str(data.get("token", "")).strip()
    password = str(data.get("password", ""))
    confirm = str(data.get("confirm_password", ""))

    if len(password) < 8:
        return jsonify({
            "error": "New password must be at least 8 characters."
        }), 400

    if password != confirm:
        return jsonify({"error": "Passwords do not match."}), 400

    with get_db() as conn:
        record = conn.execute(
            """
            SELECT token_hash, expires_at
            FROM password_resets
            WHERE email = ?
            """,
            (email,),
        ).fetchone()

        if not record or not check_password_hash(
            record["token_hash"], token
        ):
            return jsonify({
                "error": "Reset token is invalid. Request a new one."
            }), 400

        if datetime.fromisoformat(
            record["expires_at"]
        ) < datetime.now(timezone.utc):
            conn.execute(
                "DELETE FROM password_resets WHERE email = ?",
                (email,),
            )
            return jsonify({
                "error": "Reset token has expired. Request a new one."
            }), 400

        conn.execute(
            """
            UPDATE users
            SET password_hash = ?
            WHERE email = ?
            """,
            (generate_password_hash(password), email),
        )

        conn.execute(
            "DELETE FROM password_resets WHERE email = ?",
            (email,),
        )

    return jsonify({
        "message": "Password updated. You can now sign in.",
        "redirect": url_for("login_page"),
    })


# ---------------- LOGOUT ----------------

@app.post("/api/auth/logout")
def logout():
    session.clear()
    return jsonify({"redirect": url_for("login_page")})


# ---------------- DASHBOARD ----------------

@app.get("/dashboard")
def dashboard():
    if not session.get("user_id"):
        return login_required_page()

    bundle, metrics = load_artifacts()

    return render_template(
        "index.html",
        model_ready=bundle is not None,
        best_model=metrics.get("best_model", "Not trained yet"),
        metrics=metrics.get("metrics", []),
        user_email=session.get("user_email", ""),
    )


# ---------------- HEALTH CHECK ----------------

@app.get("/api/health")
def health():
    bundle, _ = load_artifacts()

    return jsonify({
        "status": "ok",
        "model_ready": bundle is not None,
    })


# ---------------- PROPERTY PREDICTION ----------------

@app.post("/api/predict")
def predict():
    if not session.get("user_id"):
        return api_login_required()

    bundle, metrics = load_artifacts()

    if bundle is None:
        return jsonify({
            "error": (
                "Model is not trained yet. "
                "Run `python train_model.py` first."
            )
        }), 503

    payload = request.get_json(silent=True)

    if not isinstance(payload, dict):
        return jsonify({
            "error": "Send a JSON object with the property details."
        }), 400

    row = {}

    try:
        for col in bundle["feature_columns"]:
            value = payload.get(col)

            if value is None or (
                isinstance(value, str) and not value.strip()
            ):
                return jsonify({
                    "error": f"Missing required field: {col}"
                }), 400

            if col in bundle["numeric_features"]:
                number = float(value)

                if not np.isfinite(number) or number < 0:
                    return jsonify({
                        "error": (
                            f"{col} must be a valid "
                            "non-negative number."
                        )
                    }), 400

                integer_fields = {
                    "BHK",
                    "Bathrooms",
                    "Floor_Number",
                    "Total_Floors",
                    "Age_of_Property",
                    "Parking",
                    "Lift_Available",
                    "Gated_Community",
                }

                if col in integer_fields and not number.is_integer():
                    return jsonify({
                        "error": f"{col} must be a whole number."
                    }), 400

                row[col] = number

            else:
                row[col] = str(value).strip()

        X_new = pd.DataFrame(
            [row],
            columns=bundle["feature_columns"],
        )

        prediction = max(
            0.0,
            float(bundle["model"].predict(X_new)[0]),
        )

        best_metrics = next(
            (
                metric
                for metric in metrics.get("metrics", [])
                if metric.get("model") == bundle.get("best_model_name")
            ),
            None,
        )

        return jsonify({
            "predicted_price_lakhs": round(prediction, 2),
            "predicted_price_crore": round(prediction / 100.0, 3),
            "formatted_price": f"₹{prediction:,.2f} lakh",
            "currency_note": (
                "Experimental estimate from the supplied dataset; "
                "not a verified market valuation. Confirm current "
                "local prices before buying."
            ),
            "model": bundle.get("best_model_name", "Trained model"),
            "test_metrics": best_metrics,
            "city": row.get("City"),
            "price_unit": "INR lakhs",
        })

    except (TypeError, ValueError) as exc:
        return jsonify({"error": f"Invalid input: {exc}"}), 400


# ---------------- ANALYTICS PAGE ----------------

@app.get("/analysis")
def analysis():
    if not session.get("user_id"):
        return login_required_page()

    reports_dir = ROOT / "reports"
    comparison_path = reports_dir / "model_comparison.csv"
    hypothesis_path = reports_dir / "hypothesis_test.json"

    if not comparison_path.exists() or not hypothesis_path.exists():
        return (
            "Analysis reports not found. Run python train_model.py first.",
            503,
        )

    comparison = pd.read_csv(comparison_path).to_dict(
        orient="records"
    )

    hypothesis = json.loads(
        hypothesis_path.read_text(encoding="utf-8")
    )

    # Pass actual dataset observations to the scatter plot.
    scatter_data = []

    if DATASET_PATH.exists():
        df = pd.read_csv(DATASET_PATH)

        required_columns = [
            "Super_Area_SqFt",
            "Price_INR_Lakhs",
        ]

        if all(column in df.columns for column in required_columns):
            plot_df = df[required_columns].copy()

            plot_df["Super_Area_SqFt"] = pd.to_numeric(
                plot_df["Super_Area_SqFt"],
                errors="coerce",
            )

            plot_df["Price_INR_Lakhs"] = pd.to_numeric(
                plot_df["Price_INR_Lakhs"],
                errors="coerce",
            )

            plot_df = plot_df.replace(
                [np.inf, -np.inf],
                np.nan,
            ).dropna()

            plot_df = plot_df[
                (plot_df["Super_Area_SqFt"] > 0)
                & (plot_df["Price_INR_Lakhs"] >= 0)
            ]

            # Use a reproducible sample so the chart remains responsive.
            if len(plot_df) > 500:
                plot_df = plot_df.sample(
                    n=500,
                    random_state=42,
                )

            scatter_data = plot_df.rename(
                columns={
                    "Super_Area_SqFt": "area",
                    "Price_INR_Lakhs": "price",
                }
            ).to_dict(orient="records")

    return render_template(
        "analysis.html",
        comparison=comparison,
        hypothesis=hypothesis,
        scatter_data=scatter_data,
        user_email=session.get("user_email", ""),
    )


# ---------------- REPORT FILES ----------------

@app.get("/reports/<path:filename>")
def report_image(filename):
    return send_from_directory(ROOT / "reports", filename)


# ---------------- START APP ----------------

if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True,
    )
