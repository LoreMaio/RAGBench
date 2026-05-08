import os
from flask import Flask, render_template, send_from_directory
from flask_wtf.csrf import CSRFProtect
from config import SECRET_KEY
import database
from routes.suites    import suites_bp
from routes.runs      import runs_bp
from routes.results   import results_bp
from routes.reports   import reports_bp
from routes.settings  import settings_bp, load_settings_from_db
from routes.knowledge import knowledge_bp
from routes.compare  import compare_bp
from routes.system_context import system_context_bp
from routes.run_templates  import run_templates_bp
from routes.schedules      import schedules_bp

app = Flask(__name__, static_folder="static", template_folder="templates")
app.config["SECRET_KEY"]    = SECRET_KEY
app.config["WTF_CSRF_TIME_LIMIT"] = None

csrf = CSRFProtect(app)

# CSRF exempt for API routes (token passed via header X-CSRFToken)
csrf.exempt(suites_bp)
csrf.exempt(runs_bp)
csrf.exempt(results_bp)
csrf.exempt(reports_bp)
csrf.exempt(settings_bp)
csrf.exempt(knowledge_bp)
csrf.exempt(compare_bp)
csrf.exempt(system_context_bp)
csrf.exempt(run_templates_bp)
csrf.exempt(schedules_bp)

app.register_blueprint(suites_bp)
app.register_blueprint(runs_bp)
app.register_blueprint(results_bp)
app.register_blueprint(reports_bp)
app.register_blueprint(settings_bp)
app.register_blueprint(knowledge_bp)
app.register_blueprint(compare_bp)
app.register_blueprint(system_context_bp)
app.register_blueprint(run_templates_bp)
app.register_blueprint(schedules_bp)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/health")
def health():
    return {"status": "ok"}


with app.app_context():
    database.create_indexes()
    load_settings_from_db()

import os
if not app.debug or os.environ.get("WERKZEUG_RUN_MAIN") == "true":
    from services.scheduler import init_scheduler
    init_scheduler(app)

if __name__ == "__main__":
    app.run(debug=True, port=5001, threaded=True)
