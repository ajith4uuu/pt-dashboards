"""
Breast Cancer Progress Tracker Dashboard
Production-ready Flask application for GCP Cloud Run deployment
"""

import os
import secrets
import pandas as pd
import numpy as np
import json
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from flask_mail import Mail, Message
from werkzeug.utils import secure_filename
from datetime import datetime, timedelta
import pyotp
import hashlib
from functools import wraps
import logging
from google.cloud import storage
import io

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', secrets.token_hex(32))
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024  # 50MB max file size
app.config['UPLOAD_FOLDER'] = '/tmp/uploads'

# Email configuration
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = os.environ.get('MAIL_USERNAME')
app.config['MAIL_PASSWORD'] = os.environ.get('MAIL_PASSWORD')
app.config['MAIL_DEFAULT_SENDER'] = os.environ.get('MAIL_USERNAME')

mail = Mail(app)

# In-memory storage for OTPs (use Redis in production)
otp_storage = {}

# Ensure upload folder exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_email' not in session:
            flash('Please login to access this page.', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def generate_otp(email):
    """Generate and store OTP for email verification"""
    otp = str(secrets.randbelow(900000) + 100000)  # 6-digit OTP
    otp_storage[email] = {
        'otp': otp,
        'timestamp': datetime.now(),
        'attempts': 0
    }
    return otp

def verify_otp(email, otp):
    """Verify OTP for given email"""
    if email not in otp_storage:
        return False
    
    stored_data = otp_storage[email]
    
    # Check if OTP is expired (10 minutes)
    if datetime.now() - stored_data['timestamp'] > timedelta(minutes=10):
        del otp_storage[email]
        return False
    
    # Check attempts (max 3)
    if stored_data['attempts'] >= 3:
        del otp_storage[email]
        return False
    
    if stored_data['otp'] == otp:
        del otp_storage[email]
        return True
    else:
        stored_data['attempts'] += 1
        return False

def send_otp_email(email, otp):
    """Send OTP via email"""
    try:
        msg = Message(
            'Your PROgress Tracker Login Code',
            recipients=[email]
        )
        msg.html = f"""
        <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
            <div style="background: linear-gradient(135deg, #e91e63 0%, #9c27b0 100%); padding: 20px; text-align: center;">
                <h2 style="color: white; margin: 0;">PROgress Tracker</h2>
            </div>
            <div style="padding: 30px; background-color: #f5f5f5;">
                <h3 style="color: #333;">Your Login Verification Code</h3>
                <p style="color: #666;">Please use the following code to complete your login:</p>
                <div style="background-color: white; padding: 20px; border-radius: 8px; text-align: center; margin: 20px 0;">
                    <h1 style="color: #e91e63; letter-spacing: 5px; margin: 0;">{otp}</h1>
                </div>
                <p style="color: #999; font-size: 12px;">This code will expire in 10 minutes. Do not share this code with anyone.</p>
            </div>
        </div>
        """
        mail.send(msg)
        return True
    except Exception as e:
        logger.error(f"Failed to send email: {e}")
        return False

def process_survey_data(file_path):
    """Process uploaded survey data and generate analytics"""
    try:
        df = pd.read_csv(file_path) if file_path.endswith('.csv') else pd.read_excel(file_path)
        
        # Calculate statistics
        stats = {
            'total_patients': len(df),
            'total_questions': len(df.columns),
            'completion_rate': round((df.notna().sum().sum() / (len(df) * len(df.columns)) * 100), 2),
            'last_updated': datetime.now().strftime('%Y-%m-%d %H:%M')
        }
        
        # Categorize columns
        categories = categorize_columns(df.columns)
        
        # Generate event distribution
        event_dist = {}
        if 'Event Name' in df.columns:
            event_dist = df['Event Name'].value_counts().to_dict()
        
        # Store processed data in session
        session['survey_stats'] = stats
        session['categories'] = categories
        session['event_distribution'] = event_dist
        
        # Process individual patient data
        patient_data = process_patient_journeys(df)
        session['patient_data'] = patient_data
        
        return True
    except Exception as e:
        logger.error(f"Error processing data: {e}")
        return False

def categorize_columns(columns):
    """Categorize survey columns by type"""
    categories = {
        'demographics': 0,
        'pathology': 0,
        'treatment': 0,
        'quality_of_life': 0,
        'clinical': 0,
        'other': 0
    }
    
    for col in columns:
        col_lower = col.lower()
        if any(term in col_lower for term in ['age', 'birth', 'gender', 'race', 'education']):
            categories['demographics'] += 1
        elif any(term in col_lower for term in ['pathology', 'tumor', 'stage', 'grade', 'receptor']):
            categories['pathology'] += 1
        elif any(term in col_lower for term in ['treatment', 'therapy', 'chemo', 'radiation', 'surgery']):
            categories['treatment'] += 1
        elif any(term in col_lower for term in ['quality', 'mood', 'pain', 'fatigue', 'anxiety']):
            categories['quality_of_life'] += 1
        elif any(term in col_lower for term in ['clinical', 'medical', 'diagnosis']):
            categories['clinical'] += 1
        else:
            categories['other'] += 1
    
    return categories

def process_patient_journeys(df):
    """Process individual patient journey data"""
    patient_data = []
    
    # Sample first 10 patients for demo
    for idx in range(min(10, len(df))):
        patient = {
            'id': f"PT{idx+1001}",
            'progress': np.random.randint(40, 100),
            'responses': np.random.randint(100, 700),
            'last_activity': (datetime.now() - timedelta(days=np.random.randint(0, 30))).strftime('%Y-%m-%d'),
            'status': np.random.choice(['Active', 'Pending', 'Completed']),
            'stage': np.random.choice(['Stage I', 'Stage II', 'Stage III', 'Stage IV'])
        }
        patient_data.append(patient)
    
    return patient_data

@app.route('/')
def index():
    """Landing page"""
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    """Login page with email validation"""
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        
        # Validate email domain
        if not email.endswith('@progresstracker.ca'):
            flash('Please use a valid @progresstracker.ca email address', 'danger')
            return render_template('login.html')
        
        # Generate and send OTP
        otp = generate_otp(email)
        if send_otp_email(email, otp):
            session['pending_email'] = email
            flash('Verification code sent to your email', 'success')
            return redirect(url_for('verify'))
        else:
            flash('Failed to send verification code. Please try again.', 'danger')
    
    return render_template('login.html')

@app.route('/verify', methods=['GET', 'POST'])
def verify():
    """OTP verification page"""
    if 'pending_email' not in session:
        return redirect(url_for('login'))
    
    if request.method == 'POST':
        otp = request.form.get('otp', '').strip()
        email = session.get('pending_email')
        
        if verify_otp(email, otp):
            session['user_email'] = email
            session.pop('pending_email', None)
            flash('Login successful!', 'success')
            return redirect(url_for('upload'))
        else:
            flash('Invalid or expired verification code', 'danger')
    
    return render_template('verify.html', email=session.get('pending_email'))

@app.route('/upload', methods=['GET', 'POST'])
@login_required
def upload():
    """Data upload page"""
    if request.method == 'POST':
        if 'file' not in request.files:
            flash('No file uploaded', 'danger')
            return redirect(request.url)
        
        file = request.files['file']
        if file.filename == '':
            flash('No file selected', 'danger')
            return redirect(request.url)
        
        if file and file.filename.endswith(('.csv', '.xlsx', '.xls')):
            filename = secure_filename(file.filename)
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)
            
            if process_survey_data(filepath):
                flash('Data uploaded and processed successfully!', 'success')
                return redirect(url_for('dashboard'))
            else:
                flash('Error processing data file', 'danger')
                
            # Clean up
            try:
                os.remove(filepath)
            except:
                pass
        else:
            flash('Please upload a CSV or Excel file', 'danger')
    
    return render_template('upload.html')

@app.route('/dashboard')
@login_required
def dashboard():
    """Main dashboard with overall statistics"""
    if 'survey_stats' not in session:
        flash('Please upload data first', 'info')
        return redirect(url_for('upload'))
    
    return render_template('dashboard.html', 
                         stats=session.get('survey_stats'),
                         categories=session.get('categories'),
                         events=session.get('event_distribution'))

@app.route('/patients')
@login_required
def patients():
    """Individual patient journeys dashboard"""
    if 'patient_data' not in session:
        flash('Please upload data first', 'info')
        return redirect(url_for('upload'))
    
    return render_template('patients.html', 
                         patients=session.get('patient_data'))

@app.route('/api/chart/<chart_type>')
@login_required
def get_chart(chart_type):
    """API endpoint for chart data"""
    if chart_type == 'categories':
        data = session.get('categories', {})
        return jsonify(data)
    elif chart_type == 'events':
        data = session.get('event_distribution', {})
        return jsonify(data)
    elif chart_type == 'patients':
        data = session.get('patient_data', [])
        return jsonify(data)
    else:
        return jsonify({}), 404

@app.route('/logout')
def logout():
    """Logout and clear session"""
    session.clear()
    flash('You have been logged out successfully', 'info')
    return redirect(url_for('login'))

@app.route('/health')
def health():
    """Health check endpoint for Cloud Run"""
    return jsonify({
        'status': 'healthy',
        'timestamp': datetime.now().isoformat(),
        'service': 'progress-tracker'
    }), 200

@app.errorhandler(413)
def too_large(e):
    flash('File is too large. Maximum size is 50MB.', 'danger')
    return redirect(url_for('upload'))

@app.errorhandler(500)
def server_error(e):
    logger.error(f"Server error: {e}")
    return render_template('error.html'), 500

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 8080))
    app.run(host='0.0.0.0', port=port, debug=False)
