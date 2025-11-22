from flask import Flask, render_template, request, redirect, session, url_for, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import func
from datetime import datetime
import os
import secrets


app = Flask(__name__, static_folder='.', static_url_path='/static')
app.secret_key = "flight_booking_system_secret"

basedir = os.path.abspath(os.path.dirname(__file__))
instance_folder = os.path.join(basedir, 'instance')
os.makedirs(instance_folder, exist_ok=True)

db_path = os.path.join(instance_folder, 'flight_booking.db')
app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{db_path}"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    is_admin = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Flight(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    flight_number = db.Column(db.String(50), unique=True, nullable=False)
    airline = db.Column(db.String(150), nullable=False)
    origin = db.Column(db.String(120), nullable=False)
    destination = db.Column(db.String(120), nullable=False)
    departure_time = db.Column(db.DateTime, nullable=False)
    arrival_time = db.Column(db.DateTime, nullable=False)
    price = db.Column(db.Float, nullable=False)
    available_seats = db.Column(db.Integer, default=0, nullable=False)
    total_seats = db.Column(db.Integer, default=0, nullable=False)
    aircraft_type = db.Column(db.String(50), nullable=True)
    status = db.Column(db.String(50), default="Scheduled", nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    bookings = db.relationship('Booking', backref='flight', lazy=True, cascade='all, delete-orphan')

    def booked_seats(self):
        return sum(booking.seats_count for booking in self.bookings if booking.status == 'Confirmed')
    
    def remaining_seats(self):
        return self.available_seats - self.booked_seats()


class Booking(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    flight_id = db.Column(db.Integer, db.ForeignKey('flight.id'), nullable=False)
    passenger_name = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(255), nullable=False)
    phone = db.Column(db.String(30), nullable=False)
    seats_count = db.Column(db.Integer, default=1, nullable=False)
    total_price = db.Column(db.Float, nullable=False)
    booking_reference = db.Column(db.String(50), unique=True, nullable=False)
    status = db.Column(db.String(50), default="Confirmed", nullable=False)
    special_requests = db.Column(db.Text, nullable=True)
    booked_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


def safe_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def safe_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


@app.route('/')
def index():
    if 'username' in session:
        return redirect(url_for('dashboard'))
    return render_template('Homepage.html')


@app.route('/loginpage')
def loginpage():
    return render_template('Loginpage.html')


@app.route('/about')
def aboutpage():
    return render_template('Aboutpage.html')


@app.route('/registerpage')
def registerpage():
    return render_template('Register.html')


@app.route('/dashboard')
def dashboard():
    if 'username' not in session:
        return redirect(url_for('index'))

    current_user = User.query.filter_by(username=session['username']).first()
    if not current_user:
        flash('User not found. Please log in again.', 'error')
        return redirect(url_for('loginpage'))

    total_flights = Flight.query.count()
    total_bookings = Booking.query.count()
    confirmed_bookings = Booking.query.filter_by(status='Confirmed').count()
    total_revenue = db.session.query(func.sum(Booking.total_price)).filter(Booking.status == 'Confirmed').scalar() or 0
    avg_flight_price = db.session.query(func.avg(Flight.price)).scalar() or 0
    total_available_seats = db.session.query(func.sum(Flight.available_seats)).scalar() or 0

    recent_flights = Flight.query.order_by(Flight.departure_time.asc()).limit(10).all()
    recent_bookings = Booking.query.order_by(Booking.booked_at.desc()).limit(10).all()

    return render_template(
        'Dashboard.html',
        username=current_user.username,
        is_admin=current_user.is_admin,
        total_flights=total_flights,
        total_bookings=total_bookings,
        confirmed_bookings=confirmed_bookings,
        total_revenue=total_revenue,
        avg_flight_price=avg_flight_price,
        total_available_seats=total_available_seats,
        recent_flights=recent_flights,
        recent_bookings=recent_bookings
    )


@app.route('/login', methods=['POST'])
def login():
    try:
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()

        if not username or not password:
            flash('Username and password are required.', 'error')
            return redirect(url_for('loginpage'))

        user = User.query.filter_by(username=username).first()

        if user and user.check_password(password):
            session['username'] = username
            flash('Welcome back! Your flight booking system is ready.', 'success')
            return redirect(url_for('dashboard'))

        flash('Invalid username or password. Please try again.', 'error')
        return redirect(url_for('loginpage'))
    except Exception as exc:
        flash('An error occurred during login. Please try again.', 'error')
        print(f"Login error: {exc}")
        return redirect(url_for('loginpage'))


@app.route('/register', methods=['POST'])
def register():
    try:
        username = request.form.get('new_username', '').strip()
        password = request.form.get('new_password', '').strip()

        if not username or not password:
            flash('Username and password are required.', 'error')
            return redirect(url_for('registerpage'))

        user = User.query.filter_by(username=username).first()
        if user:
            flash('Username already exists. Please choose a different username.', 'error')
            return redirect(url_for('registerpage'))

        is_first_user = User.query.first() is None
        new_user = User(username=username, is_admin=is_first_user)
        new_user.set_password(password)
        db.session.add(new_user)
        db.session.commit()

        session['username'] = username
        flash('Account created successfully! Welcome to the Flight Booking System.', 'success')
        return redirect(url_for('dashboard'))
    except Exception as exc:
        db.session.rollback()
        flash('An error occurred during registration. Please try again.', 'error')
        print(f"Registration error: {exc}")
        return redirect(url_for('registerpage'))


@app.route('/logout')
def logout():
    session.pop('username', None)
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))


@app.route('/flight/create', methods=['POST'])
def create_flight():
    if 'username' not in session:
        return redirect(url_for('index'))

    try:
        flight_number = request.form.get('flight_number', '').strip()
        airline = request.form.get('airline', '').strip()
        origin = request.form.get('origin', '').strip()
        destination = request.form.get('destination', '').strip()
        departure_time_str = request.form.get('departure_time', '').strip()
        arrival_time_str = request.form.get('arrival_time', '').strip()
        price = safe_float(request.form.get('price', 0))
        available_seats = safe_int(request.form.get('available_seats', 0), 0)
        total_seats = safe_int(request.form.get('total_seats', 0), 0)
        aircraft_type = request.form.get('aircraft_type', '').strip()
        status = request.form.get('status', 'Scheduled').strip() or 'Scheduled'

        if not flight_number or not airline or not origin or not destination:
            flash('Flight number, airline, origin, and destination are required.', 'error')
            return redirect(url_for('dashboard'))

        if not departure_time_str or not arrival_time_str:
            flash('Departure and arrival times are required.', 'error')
            return redirect(url_for('dashboard'))

        try:
            departure_time = datetime.strptime(departure_time_str, '%Y-%m-%dT%H:%M')
            arrival_time = datetime.strptime(arrival_time_str, '%Y-%m-%dT%H:%M')
        except ValueError:
            flash('Invalid date/time format. Please use the correct format.', 'error')
            return redirect(url_for('dashboard'))

        if arrival_time <= departure_time:
            flash('Arrival time must be after departure time.', 'error')
            return redirect(url_for('dashboard'))

        existing = Flight.query.filter_by(flight_number=flight_number).first()
        if existing:
            flash('A flight with this flight number already exists.', 'error')
            return redirect(url_for('dashboard'))

        new_flight = Flight(
            flight_number=flight_number,
            airline=airline,
            origin=origin,
            destination=destination,
            departure_time=departure_time,
            arrival_time=arrival_time,
            price=price,
            available_seats=available_seats,
            total_seats=total_seats if total_seats > 0 else available_seats,
            aircraft_type=aircraft_type if aircraft_type else None,
            status=status
        )
        db.session.add(new_flight)
        db.session.commit()
        flash('Flight added successfully!', 'success')
    except Exception as exc:
        db.session.rollback()
        flash('An error occurred while saving the flight record.', 'error')
        print(f"Flight creation error: {exc}")
    return redirect(url_for('dashboard'))


@app.route('/flight/<int:flight_id>/edit', methods=['POST'])
def edit_flight(flight_id):
    if 'username' not in session:
        return redirect(url_for('index'))

    try:
        flight = Flight.query.get_or_404(flight_id)

        flight_number = request.form.get('flight_number', '').strip()
        airline = request.form.get('airline', '').strip()
        origin = request.form.get('origin', '').strip()
        destination = request.form.get('destination', '').strip()
        departure_time_str = request.form.get('departure_time', '').strip()
        arrival_time_str = request.form.get('arrival_time', '').strip()
        price = request.form.get('price', '').strip()
        available_seats = request.form.get('available_seats', '').strip()
        total_seats = request.form.get('total_seats', '').strip()
        aircraft_type = request.form.get('aircraft_type', '').strip()
        status = request.form.get('status', '').strip()

        if flight_number and flight_number != flight.flight_number:
            existing = Flight.query.filter_by(flight_number=flight_number).first()
            if existing:
                flash('Another flight already uses this flight number.', 'error')
                return redirect(url_for('dashboard'))
            flight.flight_number = flight_number
        if airline:
            flight.airline = airline
        if origin:
            flight.origin = origin
        if destination:
            flight.destination = destination
        if departure_time_str:
            try:
                flight.departure_time = datetime.strptime(departure_time_str, '%Y-%m-%dT%H:%M')
            except ValueError:
                pass
        if arrival_time_str:
            try:
                flight.arrival_time = datetime.strptime(arrival_time_str, '%Y-%m-%dT%H:%M')
            except ValueError:
                pass
        if price:
            flight.price = safe_float(price, flight.price)
        if available_seats:
            flight.available_seats = safe_int(available_seats, flight.available_seats)
        if total_seats:
            flight.total_seats = safe_int(total_seats, flight.total_seats)
        if aircraft_type is not None:
            flight.aircraft_type = aircraft_type if aircraft_type else None
        if status:
            flight.status = status

        db.session.commit()
        flash('Flight updated successfully!', 'success')
    except Exception as exc:
        db.session.rollback()
        flash('An error occurred while updating the flight.', 'error')
        print(f"Flight update error: {exc}")
    return redirect(url_for('dashboard'))


@app.route('/flight/<int:flight_id>/delete', methods=['POST'])
def delete_flight(flight_id):
    if 'username' not in session:
        return redirect(url_for('index'))

    try:
        flight = Flight.query.get_or_404(flight_id)
        db.session.delete(flight)
        db.session.commit()
        flash('Flight removed successfully.', 'info')
    except Exception as exc:
        db.session.rollback()
        flash('An error occurred while deleting the flight.', 'error')
        print(f"Flight deletion error: {exc}")
    return redirect(url_for('dashboard'))


@app.route('/booking/create', methods=['POST'])
def create_booking():
    if 'username' not in session:
        return redirect(url_for('index'))

    try:
        flight_id = safe_int(request.form.get('flight_id'))
        passenger_name = request.form.get('passenger_name', '').strip()
        email = request.form.get('email', '').strip()
        phone = request.form.get('phone', '').strip()
        seats_count = safe_int(request.form.get('seats_count', 1), 1)
        special_requests = request.form.get('special_requests', '').strip()

        if not flight_id or not passenger_name or not email or not phone:
            flash('Flight, passenger name, email, and phone are required.', 'error')
            return redirect(url_for('dashboard'))

        flight = Flight.query.get_or_404(flight_id)
        
        if seats_count <= 0:
            flash('Number of seats must be at least 1.', 'error')
            return redirect(url_for('dashboard'))

        if flight.remaining_seats() < seats_count:
            flash(f'Not enough seats available. Only {flight.remaining_seats()} seats remaining.', 'error')
            return redirect(url_for('dashboard'))

        booking_reference = f"BK{secrets.token_hex(4).upper()}"
        while Booking.query.filter_by(booking_reference=booking_reference).first():
            booking_reference = f"BK{secrets.token_hex(4).upper()}"

        total_price = flight.price * seats_count

        booking = Booking(
            flight_id=flight.id,
            passenger_name=passenger_name,
            email=email,
            phone=phone,
            seats_count=seats_count,
            total_price=total_price,
            booking_reference=booking_reference,
            status='Confirmed',
            special_requests=special_requests if special_requests else None
        )
        db.session.add(booking)
        db.session.commit()
        flash(f'Booking confirmed! Reference: {booking_reference}', 'success')
    except Exception as exc:
        db.session.rollback()
        flash('An error occurred while creating the booking.', 'error')
        print(f"Booking creation error: {exc}")
    return redirect(url_for('dashboard'))


@app.route('/booking/<int:booking_id>/delete', methods=['POST'])
def delete_booking(booking_id):
    if 'username' not in session:
        return redirect(url_for('index'))

    try:
        booking = Booking.query.get_or_404(booking_id)
        db.session.delete(booking)
        db.session.commit()
        flash('Booking cancelled successfully.', 'info')
    except Exception as exc:
        db.session.rollback()
        flash('Unable to cancel booking at this time.', 'error')
        print(f"Booking deletion error: {exc}")
    return redirect(url_for('dashboard'))


@app.route('/reports')
def reports():
    if 'username' not in session:
        return redirect(url_for('index'))

    try:
        flights = Flight.query.order_by(Flight.departure_time.asc()).all()
        bookings = Booking.query.order_by(Booking.booked_at.desc()).all()

        route_summary = db.session.query(
            Flight.origin.label('origin'),
            Flight.destination.label('destination'),
            func.count(Flight.id).label('flight_count'),
            func.sum(Booking.seats_count).label('booked_seats'),
            func.coalesce(func.sum(Booking.total_price), 0).label('revenue')
        ).outerjoin(Booking, (Booking.flight_id == Flight.id) & (Booking.status == 'Confirmed')).group_by(Flight.origin, Flight.destination).order_by(Flight.origin.asc()).all()

        total_revenue = db.session.query(func.sum(Booking.total_price)).filter(Booking.status == 'Confirmed').scalar() or 0
        total_bookings = Booking.query.filter_by(status='Confirmed').count()

        return render_template(
            'Reports.html',
            flights=flights,
            bookings=bookings,
            route_summary=route_summary,
            total_revenue=total_revenue,
            total_bookings=total_bookings
        )
    except Exception as exc:
        flash('An error occurred while loading the reports.', 'error')
        print(f"Reports error: {exc}")
        return redirect(url_for('dashboard'))


@app.route('/change_password', methods=['POST'])
def change_password():
    if 'username' not in session:
        return redirect(url_for('index'))

    current_user = User.query.filter_by(username=session['username']).first()
    current_password = request.form.get('current_password', '')
    new_password = request.form.get('new_password', '')

    if not current_user or not current_user.check_password(current_password):
        flash('Incorrect current password.', 'error')
        return redirect(url_for('dashboard'))

    if not new_password:
        flash('New password cannot be empty.', 'error')
        return redirect(url_for('dashboard'))

    current_user.set_password(new_password)
    db.session.commit()
    flash('Password updated successfully.', 'success')
    return redirect(url_for('dashboard'))


@app.route('/api/flights')
def api_flights():
    if 'username' not in session:
        return jsonify([])

    flights = Flight.query.order_by(Flight.departure_time.asc()).all()
    return jsonify([
        {
            'id': flight.id,
            'flight_number': flight.flight_number,
            'airline': flight.airline,
            'origin': flight.origin,
            'destination': flight.destination,
            'departure_time': flight.departure_time.isoformat(),
            'arrival_time': flight.arrival_time.isoformat(),
            'price': flight.price,
            'available_seats': flight.available_seats,
            'remaining_seats': flight.remaining_seats()
        }
        for flight in flights
    ])


@app.route('/api/bookings')
def api_bookings():
    if 'username' not in session:
        return jsonify([])

    bookings = Booking.query.order_by(Booking.booked_at.desc()).all()
    return jsonify([
        {
            'id': booking.id,
            'flight': booking.flight.flight_number,
            'passenger_name': booking.passenger_name,
            'total_price': booking.total_price,
            'booked_at': booking.booked_at.isoformat(),
            'booking_reference': booking.booking_reference,
            'status': booking.status
        }
        for booking in bookings
    ])


def init_db():
    with app.app_context():
        try:
            db.create_all()
            if os.path.exists(db_path):
                file_size = os.path.getsize(db_path)
                print("Database initialized successfully!")
                print(f"Location: {db_path}")
                print(f"Size: {file_size} bytes")
                print("Tables: User, Flight, Booking")
            else:
                print(f"Warning: Database file not found at {db_path}")
        except Exception as exc:
            print(f"Error initializing database: {exc}")


if __name__ == '__main__':
    init_db()
    app.run(debug=True)
