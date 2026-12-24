from flask import Blueprint, render_template, session, redirect, url_for

raja_mantri_bp = Blueprint('raja_mantri', __name__)

@raja_mantri_bp.route('/')
def index():
    """Raja Mantri game page"""
    user = session.get('user')
    if not user:
        return redirect(url_for('home'))

    return render_template('games/raja_mantri.html', user=user)
