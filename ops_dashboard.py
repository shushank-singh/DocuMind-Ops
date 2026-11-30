from flask import Flask, render_template
from sqlalchemy import func

from app.database import RequestLog, SessionLocal, init_db

app = Flask(__name__, template_folder="templates")


@app.route("/")
def dashboard():
    init_db()
    db = SessionLocal()
    try:
        total_requests = db.query(RequestLog).count()
        cached_hits = db.query(RequestLog).filter(RequestLog.cached.is_(True)).count()
        avg_latency = db.query(func.avg(RequestLog.latency_ms)).scalar() or 0.0
        total_tokens = (
            db.query(func.sum(RequestLog.input_tokens + RequestLog.output_tokens)).scalar() or 0
        )
        recent_logs = (
            db.query(RequestLog).order_by(RequestLog.created_at.desc()).limit(25).all()
        )
        cache_rate = round((cached_hits / total_requests) * 100, 1) if total_requests else 0.0

        return render_template(
            "dashboard.html",
            total_requests=total_requests,
            cache_rate=cache_rate,
            avg_latency=round(avg_latency, 1),
            total_tokens=total_tokens,
            logs=recent_logs,
        )
    finally:
        db.close()


if __name__ == "__main__":
    app.run(port=5000, debug=True)
