import os
from flask import (Flask, render_template, redirect, url_for, flash, request, send_from_directory, abort)
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from flask_migrate import Migrate
from flask_socketio import SocketIO, join_room, leave_room, emit
from datetime import datetime
from slugify import slugify

from config import Config
from models import db, User, StudyGroup, GroupMember, Message

app = Flask(__name__)
app.config.from_object(Config)

db.init_app(app)
migrate = Migrate(app, db)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
socketio = SocketIO(app, cors_allowed_origins='*', async_mode='eventlet')

ALLOWED_EXTENSIONS = app.config['ALLOWED_EXTENSIONS']

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

@app.route('/')
def index():
    groups = StudyGroup.query.order_by(StudyGroup.created_at.desc()).all()
    return render_template('index.html', groups=groups)

@app.route('/register', methods=['GET','POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        if User.query.filter((User.username==username)|(User.email==email)).first():
            flash('Nom d\'utilisateur ou email déjà utilisé', 'danger')
            return redirect(url_for('register'))
        user = User(username=username, email=email, password_hash=generate_password_hash(password))
        db.session.add(user)
        db.session.commit()
        flash('Compte créé — connectez-vous', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        identifier = request.form['identifier']
        password = request.form['password']
        user = User.query.filter((User.username==identifier)|(User.email==identifier)).first()
        if user and check_password_hash(user.password_hash, password):
            login_user(user)
            flash('Connecté', 'success')
            return redirect(url_for('index'))
        flash('Identifiants invalides', 'danger')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Déconnecté', 'info')
    return redirect(url_for('index'))

@app.route('/group/create', methods=['POST'])
@login_required
def create_group():
    name = request.form.get('name')
    desc = request.form.get('description')
    if not name:
        flash('Nom du groupe requis', 'warning')
        return redirect(url_for('index'))
    slug = slugify(name)
    base = slug
    i = 1
    while StudyGroup.query.filter_by(slug=slug).first():
        slug = f"{base}-{i}"
        i += 1
    g = StudyGroup(name=name, description=desc, slug=slug)
    db.session.add(g)
    db.session.commit()
    gm = GroupMember(user_id=current_user.id, group_id=g.id, role='owner')
    db.session.add(gm)
    db.session.commit()
    flash('Groupe créé', 'success')
    return redirect(url_for('chat', group_slug=g.slug))

@app.route('/group/<group_slug>')
@login_required
def chat(group_slug):
    group = StudyGroup.query.filter_by(slug=group_slug).first_or_404()
    membership = GroupMember.query.filter_by(user_id=current_user.id, group_id=group.id).first()
    if not membership:
        gm = GroupMember(user_id=current_user.id, group_id=group.id)
        db.session.add(gm)
        db.session.commit()
    messages = Message.query.filter_by(group_id=group.id).order_by(Message.timestamp.asc()).all()
    return render_template('chat.html', group=group, messages=messages)

@app.route('/uploads/<path:filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

@socketio.on('join')
def handle_join(data):
    room = data.get('group')
    username = data.get('username')
    join_room(room)
    emit('status', {'msg': f"{username} a rejoint le groupe."}, room=room)

@socketio.on('leave')
def handle_leave(data):
    room = data.get('group')
    username = data.get('username')
    leave_room(room)
    emit('status', {'msg': f"{username} a quitté le groupe."}, room=room)

@socketio.on('send_message')
def handle_send_message(data):
    user_id = data.get('user_id')
    group_id = data.get('group_id')
    content = data.get('content')
    filename = data.get('filename')
    msg = Message(user_id=user_id, group_id=group_id, content=content, filename=filename)
    db.session.add(msg)
    db.session.commit()
    payload = {
        'id': msg.id,
        'user_id': user_id,
        'content': content,
        'filename': filename,
        'timestamp': msg.timestamp.isoformat()
    }
    room = str(group_id)
    emit('receive_message', payload, room=room)

@app.route('/group/<group_slug>/send', methods=['POST'])
@login_required
def http_send(group_slug):
    group = StudyGroup.query.filter_by(slug=group_slug).first_or_404()
    content = request.form.get('content')
    file = request.files.get('file')
    filename_saved = None
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
        timestamp = datetime.utcnow().strftime('%Y%m%d%H%M%S')
        filename_saved = f"{timestamp}_{filename}"
        file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename_saved))
    msg = Message(user_id=current_user.id, group_id=group.id, content=content, filename=filename_saved)
    db.session.add(msg)
    db.session.commit()
    socketio.emit('receive_message', {
        'id': msg.id,
        'user_id': msg.user_id,
        'content': msg.content,
        'filename': msg.filename,
        'timestamp': msg.timestamp.isoformat()
    }, room=str(group.id))
    return redirect(url_for('chat', group_slug=group.slug))

if __name__ == '__main__':
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    socketio.run(app, host='0.0.0.0', port=int(os.environ.get('PORT', 5000)))
