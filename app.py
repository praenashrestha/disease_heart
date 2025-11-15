import pickle
import json
from flask import Flask, request, jsonify, render_template
from flask_sqlalchemy import SQLAlchemy
from flask_bcrypt import Bcrypt
from flask_jwt_extended import create_access_token, get_jwt_identity, jwt_required, JWTManager
from functools import wraps
from flask_jwt_extended import get_jwt
import math
from datetime import datetime

import os

# -----------------------------
# App Initialization
# -----------------------------
app = Flask(__name__)

# --- Database & Auth Configuration ---
app.config['SQLALCHEMY_DATABASE_URI'] = 'postgresql://postgres:praena42767@localhost:5432/heart_disease'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# WARNING: Change this 'super-secret-key' in production!
app.config['JWT_SECRET_KEY'] = os.environ.get('JWT_SECRET_KEY', 'super-secret-key')

db = SQLAlchemy(app)
bcrypt = Bcrypt(app)
jwt = JWTManager(app)

def haversine(lat1, lon1, lat2, lon2):
    """
    Calculate the great-circle distance between two points 
    on the Earth (specified in decimal degrees) in kilometers.
    """
    # convert decimal degrees to radians 
    lon1, lat1, lon2, lat2 = map(math.radians, [lon1, lat1, lon2, lat2])

    # haversine formula 
    dlon = lon2 - lon1 
    dlat = lat2 - lat1 
    a = math.sin(dlat/2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon/2)**2
    c = 2 * math.asin(math.sqrt(a)) 
    r = 6371 # Radius of Earth in kilometers.
    return c * r

def admin_required():
    def wrapper(fn):
        @wraps(fn)
        @jwt_required()  # This decorator checks for a valid token first
        def decorator(*args, **kwargs):
            # Get the claims from the token
            claims = get_jwt()
            if claims.get("role") == "admin":
                # If role is 'admin', run the original function
                return fn(*args, **kwargs)
            else:
                # If not, return an error
                return jsonify(msg="Admins only!"), 403 # 403 Forbidden

        return decorator
    return wrapper

# -----------------------------
# Database Model
# -----------------------------
class User(db.Model):
    __tablename__ = 'user_table' 

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    dob = db.Column(db.Date, nullable=False)
    sex = db.Column(db.String(20), nullable=False)
    latitude = db.Column(db.Float, nullable=False)
    longitude = db.Column(db.Float, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(128), nullable=False) 
    
    # --- ADD THIS LINE ---
    role = db.Column(db.String(50), nullable=False, default='user')
    # ---------------------

    def __repr__(self):
        return f'<User {self.full_name}, {self.email}>'
    
    prediction_history = db.relationship('PredictHistory', backref='patient', lazy=True)

class Doctor(db.Model):
    __tablename__ = 'doctor_table'

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    dob = db.Column(db.Date, nullable=False)
    sex = db.Column(db.String(20), nullable=False)
    address = db.Column(db.String(255), nullable=True)
    latitude = db.Column(db.Float, nullable=False)
    longitude = db.Column(db.Float, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    specialization = db.Column(db.String(120), nullable=False)
    hospital_name = db.Column(db.String(120), nullable=True)
    contact_info = db.Column(db.String(100), nullable=True)
    consultation_fee = db.Column(db.Float, nullable=True)

    def __repr__(self):
        return f'<Doctor {self.full_name}, {self.specialization}>'

class PredictHistory(db.Model):
    __tablename__ = 'predict_history'

    id = db.Column(db.Integer, primary_key=True)
    
    # --- THIS IS THE CHANGE ---
    # It now links directly to the user's id in user_table
    patient_id = db.Column(db.Integer, db.ForeignKey('user_table.id'), nullable=False)
    # --------------------------

    prediction = db.Column(db.Integer, nullable=False)
    probability_heart_disease = db.Column(db.Float, nullable=False)
    timestamp = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    def __repr__(self):
        return f'<History {self.id}: UserID {self.patient_id} - Pred: {self.prediction}>'
    
# -----------------------------
# HTML Serving Endpoints
# -----------------------------

@app.route('/')
def home():
    return render_template('index.html')

@app.route('/login.html')  # <-- CHANGED
def login_page():
    return render_template('login.html')

@app.route('/register.html')  # <-- CHANGED
def register_page():
    return render_template('register.html')

@app.route('/admin-register.html')  # <-- CHANGED
def admin_register_page():
    return render_template('admin-register.html')

@app.route('/profile.html')
def profile_page():
    # This just serves the HTML file.
    # The JavaScript on the page will fetch the protected data.
    return render_template('profile.html')

# --- ADD THIS NEW ROUTE ---
@app.route('/predict.html')
def predict_page():
    # This page is for logged-in users, 
    # but the JavaScript will handle the token check.
    return render_template('predict.html')

@app.route('/admin.html')
 # Ensures only logged-in users can even try to load it
def admin_page():
    return render_template('admin.html')

@app.route('/admin_dashboard.html')
def admin_dashboard_page():
    return render_template('admin_dashboard.html')

# Page for the "Manage Users" table
@app.route('/admin_manage_users.html')
def admin_manage_users_page():
    return render_template('admin_manage_users.html')

# Page for the "Register Admin" form
@app.route('/admin_register_admin.html')
def admin_register_admin_page():
    return render_template('admin_register_admin.html')

# Page for the "Manage Doctors" table
@app.route('/admin_manage_doctors.html')
def admin_manage_doctors_page():
    return render_template('admin_manage_doctors.html')

# Page for the "Register Doctor" form
@app.route('/admin_register_doctor.html')
def admin_register_doctor_page():
    return render_template('admin_register_doctor.html')

# -----------------------------
# User Authentication Endpoints
# -----------------------------

@app.route('/register', methods=['POST'])
def register():
    data = request.get_json()

    # --- Validation ---
    try:
        if not data.get('password') or not data.get('passwordConfirm'):
            return jsonify({"error": "Password fields are required"}), 400
        
        if data['password'] != data['passwordConfirm']:
            return jsonify({"error": "Passwords do not match"}), 400

        # Check if email already exists
        existing_user = User.query.filter_by(email=data.get('email')).first()
        if existing_user:
            return jsonify({"error": "Email already exists"}), 409 # 409 Conflict

        # Expect DOB as "YYYY-MM-DD" string
        dob_date = datetime.strptime(data['dob'], '%Y-%m-%d').date()

        # Hash the password
        hashed_password = bcrypt.generate_password_hash(data['password']).decode('utf-8')

        # --- Create New User ---
        new_user = User(
            full_name=data['full_name'],
            dob=dob_date,
            sex=data['sex'],
            latitude=data['latitude'],
            longitude=data['longitude'],
            email=data['email'],
            password=hashed_password
        )

        db.session.add(new_user)
        db.session.commit()

        return jsonify({"message": f"User {new_user.full_name} registered successfully!"}), 201

    except KeyError as e:
        return jsonify({"error": f"Missing field: {str(e)}"}), 400
    except Exception as e:
        return jsonify({"error": str(e)}), 400

@app.route('/admin/register', methods=['POST'])
@admin_required()
def admin_register():
    data = request.get_json()

    try:
        if not data.get('password') or not data.get('passwordConfirm'):
            return jsonify({"error": "Password fields are required"}), 400
        
        if data['password'] != data['passwordConfirm']:
            return jsonify({"error": "Passwords do not match"}), 400

        existing_user = User.query.filter_by(email=data.get('email')).first()
        if existing_user:
            return jsonify({"error": "Email already exists"}), 409

        dob_date = datetime.strptime(data['dob'], '%Y-%m-%d').date()
        hashed_password = bcrypt.generate_password_hash(data['password']).decode('utf-8')

        # --- The only difference is here ---
        new_user = User(
            full_name=data['full_name'],
            dob=dob_date,
            sex=data['sex'],
            latitude=data['latitude'],
            longitude=data['longitude'],
            email=data['email'],
            password=hashed_password,
            role='admin'  # <-- Explicitly set the role to admin
        )
        # -----------------------------------

        db.session.add(new_user)
        db.session.commit()

        return jsonify({"message": f"Admin {new_user.full_name} registered successfully!"}), 201

    except KeyError as e:
        return jsonify({"error": f"Missing field: {str(e)}"}), 400
    except Exception as e:
        return jsonify({"error": str(e)}), 400

# ... (rest of your app code) ...

@app.route('/admin/register_doctor', methods=['POST'])
@admin_required()
def register_doctor():
    data = request.get_json()

    try:
        # Check if email already exists
        existing_doctor = Doctor.query.filter_by(email=data.get('email')).first()
        if existing_doctor:
            return jsonify({"error": "A doctor with this email already exists"}), 409

        # Expect DOB as "YYYY-MM-DD" string
        dob_date = datetime.strptime(data['dob'], '%Y-%m-%d').date()

        # Create new doctor
        new_doctor = Doctor(
            full_name=data['full_name'],
            dob=dob_date,
            sex=data['sex'],
            address=data.get('address'), # .get() allows it to be optional
            latitude=data['latitude'],
            longitude=data['longitude'],
            email=data['email'],
            specialization=data['specialization'],
            hospital_name=data.get('hospital_name'),
            contact_info=data.get('contact_info'),
            consultation_fee=data.get('consultation_fee')
        )

        db.session.add(new_doctor)
        db.session.commit()

        return jsonify({"message": f"Doctor {new_doctor.full_name} registered successfully!"}), 201

    except KeyError as e:
        return jsonify({"error": f"Missing required field: {str(e)}"}), 400
    except Exception as e:
        db.session.rollback()
        return jsonify({"error": f"An error occurred: {str(e)}"}), 500

@app.route('/admin/all_users', methods=['GET'])
@admin_required()
def get_all_users():
    try:
        # Query all users from the user_table
        users = User.query.all()

        if not users:
            return jsonify({"message": "No users found in the database"}), 404

        # Convert the list of user objects into a list of dictionaries
        results = []
        for user in users:
            results.append({
                "id": user.id,
                "full_name": user.full_name,
                "email": user.email,
                "dob": user.dob.isoformat(),
                "sex": user.sex,
                "role": user.role,
                "location": {
                    "latitude": user.latitude,
                    "longitude": user.longitude
                }
                # Note: We intentionally exclude the 'password' hash
            })

        return jsonify(results), 200

    except Exception as e:
        return jsonify({"error": f"An error occurred: {str(e)}"}), 500

@app.route('/doctors', methods=['GET'])
@jwt_required()
def get_all_doctors():
    try:
        doctors = Doctor.query.all()
        
        # Check if any doctors are registered
        if not doctors:
            return jsonify({"message": "No doctors found in the database"}), 404

        # Convert the list of doctor objects into a list of dictionaries
        results = []
        for doctor in doctors:
            results.append({
                "id": doctor.id,
                "full_name": doctor.full_name,
                "dob": doctor.dob.isoformat(), # Convert date to string
                "sex": doctor.sex,
                "address": doctor.address,
                "location": {
                    "latitude": doctor.latitude,
                    "longitude": doctor.longitude
                },
                "email": doctor.email,
                "specialization": doctor.specialization,
                "hospital_name": doctor.hospital_name,
                "contact_info": doctor.contact_info,
                "consultation_fee": doctor.consultation_fee
            })

        return jsonify(results), 200

    except Exception as e:
        return jsonify({"error": f"An error occurred: {str(e)}"}), 500

@app.route('/doctors/search', methods=['GET'])
@jwt_required()
def search_doctors():
    # Get query parameters from the URL
    name_query = request.args.get('name')
    spec_query = request.args.get('specialization')

    # Check that at least one filter is provided
    if not name_query and not spec_query:
        return jsonify({"error": "A 'name' or 'specialization' query parameter is required"}), 400

    try:
        # Start with a base query for all doctors
        query = Doctor.query

        # If a name query is present, filter by name
        if name_query:
            query = query.filter(Doctor.full_name.ilike(f'%{name_query}%'))
        
        # If a specialization query is present, filter by specialization
        if spec_query:
            query = query.filter(Doctor.specialization.ilike(f'%{spec_query}%'))

        # Now, execute the final query
        doctors = query.all()

        if not doctors:
            return jsonify({"message": "No doctors found matching your criteria"}), 404

        # Convert the results to a list of dictionaries
        results = []
        for doctor in doctors:
            results.append({
                "id": doctor.id,
                "full_name": doctor.full_name,
                "dob": doctor.dob.isoformat(),
                "sex": doctor.sex,
                "address": doctor.address,
                "location": {
                    "latitude": doctor.latitude,
                    "longitude": doctor.longitude
                },
                "email": doctor.email,
                "specialization": doctor.specialization,
                "hospital_name": doctor.hospital_name,
                "contact_info": doctor.contact_info,
                "consultation_fee": doctor.consultation_fee
            })

        return jsonify(results), 200

    except Exception as e:
        return jsonify({"error": f"An error occurred: {str(e)}"}), 500


@app.route('/login', methods=['POST'])
def login():
    data = request.get_json()
    email = data.get('email')
    password = data.get('password')

    if not email or not password:
        return jsonify({"error": "Email and password are required"}), 400

    user = User.query.filter_by(email=email).first()

    if not user or not bcrypt.check_password_hash(user.password, password):
        return jsonify({"error": "Invalid email or password"}), 401

    # --- THIS IS THE CHANGE ---
    # Add the user's role to the token's "claims"
    additional_claims = {"role": user.role}
    access_token = create_access_token(
        identity=str(user.id), 
        additional_claims=additional_claims
    )
    # --------------------------
    
    return jsonify(access_token=access_token, role=user.role), 200

@app.route('/profile', methods=['GET'])
@jwt_required()
def profile():
    # Get the user ID from the JWT token
    current_user_id = get_jwt_identity()
    user = User.query.get(current_user_id)

    if not user:
        return jsonify({"error": "User not found"}), 404

    return jsonify({
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "dob": user.dob.isoformat(), # Convert date back to string
        "sex": user.sex,
        "location": {
            "latitude": user.latitude,
            "longitude": user.longitude
        },
        "role": user.role
    }), 200

@app.route('/history', methods=['GET'])
@jwt_required()
def get_prediction_history():
    # Get the ID of the logged-in user from the JWT token
    current_user_id = get_jwt_identity()

    try:
        # Find all history records for this user
        # Order by 'timestamp' in descending order (most recent first)
        history_records = PredictHistory.query.filter_by(
            patient_id=current_user_id
        ).order_by(
            PredictHistory.timestamp.desc()
        ).all()

        # Check if any history was found
        if not history_records:
            return jsonify({"message": "No prediction history found for this user."}), 404

        # Convert the list of objects into a list of dictionaries
        results = []
        for record in history_records:
            results.append({
                "history_id": record.id,
                "patient_id": record.patient_id,
                "prediction": record.prediction,
                "probability_heart_disease": record.probability_heart_disease,
                "timestamp": record.timestamp.isoformat() # Convert datetime to string
            })

        return jsonify(results), 200

    except Exception as e:
        return jsonify({"error": f"An error occurred: {str(e)}"}), 500


# -----------------------------
# Your Existing ML Model Code
# -----------------------------

# --- Load Model Artifacts ---
try:
    with open("model.pkl", "rb") as f_model:
        model = pickle.load(f_model)
    
    with open("scaler.pkl", "rb") as f_scaler:
        scaler = pickle.load(f_scaler)
        
    with open("metadata.json", "r") as f_meta:
        metadata = json.load(f_meta)
        
    print("✅ Model, scaler, and metadata loaded successfully.")
    print(f"Serving Model: {metadata['best_model']} (Accuracy: {metadata['accuracy'] * 100:.2f}%)")

except FileNotFoundError:
    print("❌ Error: 'model.pkl', 'scaler.pkl', or 'metadata.json' not found.")
    model, scaler, metadata = None, None, None
except Exception as e:
    print(f"❌ An error occurred loading files: {e}")
    model, scaler, metadata = None, None, None

# -----------------------------
# Your Existing Predict Endpoint
# -----------------------------
 
# If you want to protect it, just add the @jwt_required() decorator
@app.route('/predict', methods=['POST'])
@jwt_required()
def predict():
    if not model or not scaler or not metadata:
        return jsonify({"error": "Model artifacts not loaded. Check server logs."}), 500

    data = request.get_json()

    try:
        # --- 1. Get User Info (Needed for email and location) ---
        current_user_id = get_jwt_identity()
        user = User.query.get(current_user_id)
        if not user:
            return jsonify({"error": "User not found"}), 404

        # --- 2. Get Model Prediction ---
        features = [
            data['age'], data['sex'], data['cp'], data['trestbps'], data['chol'],
            data['fbs'], data['restecg'], data['thalach'], data['exang'],
            data['oldpeak'], data['slope'], data['ca'], data['thal']
        ]
        
        scaled_features = scaler.transform([features])
        prediction = model.predict(scaled_features)[0]
        probability = model.predict_proba(scaled_features)[0][1]

        # --- 3. SAVE TO HISTORY (NEW) ---
        try:
            new_history_record = PredictHistory(
                # --- THIS IS THE CHANGE ---
                patient_id=user.id,
                # --------------------------
                prediction=int(prediction),
                probability_heart_disease=round(float(probability), 3)
            )
            db.session.add(new_history_record)
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            # Log this error but don't stop the request
            print(f"Error saving to history: {str(e)}")
        # --------------------------------

        # --- 4. Prepare the Base Response ---
        response_data = {
            "prediction": int(prediction),
            "probability_heart_disease": round(float(probability), 3),
            "model_in_use": metadata["best_model"],
            "model_accuracy": round(metadata["accuracy"] * 100, 2)
        }

        # --- 5. If Risk is High, Find Nearest Doctors ---
        if prediction == 1:
            user_lat, user_lon = user.latitude, user.longitude
            
            all_doctors = Doctor.query.all()
            doctors_with_distance = []

            for doctor in all_doctors:
                dist_km = haversine(user_lat, user_lon, doctor.latitude, doctor.longitude)
                doctors_with_distance.append((dist_km, doctor))
            
            doctors_with_distance.sort(key=lambda x: x[0])

            suggested_doctors = []
            for dist, doctor in doctors_with_distance[:3]:
                suggested_doctors.append({
                    "full_name": doctor.full_name,
                    "specialization": doctor.specialization,
                    "hospital_name": doctor.hospital_name,
                    "contact_info": doctor.contact_info,
                    "consultation_fee": doctor.consultation_fee,
                    "address": doctor.address,
                    "distance_km": round(dist, 2),
                    "location": {
                        "latitude": doctor.latitude,
                        "longitude": doctor.longitude
                    }
                })
            
            response_data["suggested_doctors"] = suggested_doctors

        # --- 6. Return Final Response ---
        return jsonify(response_data), 200
        
    except KeyError as e:
        return jsonify({"error": f"Missing feature in JSON payload: {str(e)}"}), 400
    except Exception as e:
        # Rollback in case the history save failed and left session open
        db.session.rollback()
        return jsonify({"error": str(e)}), 500

# -----------------------------
# Run the App
# -----------------------------
if __name__ == '__main__':
    # This command creates the 'user_table' in your database
    # if it doesn't already exist.
    with app.app_context():
        db.create_all()
        print("Database tables checked/created.")
    
    # You were using port 5432, but that's the default Postgres port.
    # It's safer to use a different port, like 5000.
    app.run(debug=True, port=5000)