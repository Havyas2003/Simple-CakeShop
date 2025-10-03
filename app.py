
from flask import Flask, render_template, request, redirect, url_for, flash, session, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
import os, datetime

app = Flask(__name__)
app.secret_key = "cakeshop-secret-key"
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///cakeshop.db"
app.config["UPLOAD_FOLDER"] = "static/uploads"

db = SQLAlchemy(app)

# ---------------------- MODELS ----------------------
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Cake(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    price = db.Column(db.Float, nullable=False)
    description = db.Column(db.Text)
    image = db.Column(db.String(200))

class Cart(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    cake_id = db.Column(db.Integer, db.ForeignKey("cake.id"), nullable=False)
    quantity = db.Column(db.Integer, default=1)

    user = db.relationship("User", backref="cart_items")
    cake = db.relationship("Cake")

class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    total = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(50), default="Placed")
    order_date = db.Column(db.DateTime, default=datetime.datetime.utcnow)

    user = db.relationship("User", backref="orders")
    items = db.relationship("OrderItem", backref="order", cascade="all, delete-orphan")

class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("order.id"), nullable=False)
    cake_id = db.Column(db.Integer, db.ForeignKey("cake.id"), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    price = db.Column(db.Float, nullable=False)

    cake = db.relationship("Cake")

# ---------------------- ROUTES ----------------------
@app.route("/")
def home():
    cakes = Cake.query.all()
    return render_template("index.html", cakes=cakes)

@app.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        if User.query.filter_by(username=username).first():
            flash("Username already exists","danger")
            return redirect(url_for("register"))
        user = User(username=username, password=generate_password_hash(password))
        db.session.add(user)
        db.session.commit()
        flash("Registered successfully. Please login.","success")
        return redirect(url_for("login"))
    return render_template("register.html")

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password, password):
            session["user_id"] = user.id
            session["username"] = user.username
            session["is_admin"] = user.is_admin
            flash("Logged in successfully","success")
            return redirect(url_for("home"))
        flash("Invalid credentials","danger")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out","info")
    return redirect(url_for("home"))

@app.route("/admin")
def admin():
    if not session.get("is_admin"):
        flash("Admin access required","warning")
        return redirect(url_for("login"))
    cakes = Cake.query.all()
    orders = Order.query.order_by(Order.order_date.desc()).all()
    return render_template("admin.html", cakes=cakes, orders=orders)

@app.route("/add_cake", methods=["GET","POST"])
def add_cake():
    if not session.get("is_admin"):
        flash("Admin access required","warning")
        return redirect(url_for("login"))
    if request.method == "POST":
        name = request.form["name"]
        price = float(request.form["price"])
        description = request.form.get("description")
        image_file = request.files.get("image")
        image_path = None
        if image_file and image_file.filename:
            image_path = os.path.join(app.config["UPLOAD_FOLDER"], image_file.filename)
            image_file.save(image_path)
        cake = Cake(name=name, price=price, description=description, image=image_file.filename if image_file else None)
        db.session.add(cake)
        db.session.commit()
        flash("Cake added","success")
        return redirect(url_for("admin"))
    return render_template("add_cake.html")

@app.route("/delete_cake/<int:cake_id>")
def delete_cake(cake_id):
    if not session.get("is_admin"):
        flash("Admin access required","warning")
        return redirect(url_for("login"))
    cake = Cake.query.get_or_404(cake_id)
    db.session.delete(cake)
    db.session.commit()
    flash("Deleted","info")
    return redirect(url_for("admin"))

@app.route("/add_to_cart/<int:cake_id>")
def add_to_cart(cake_id):
    if not session.get("user_id"):
        flash("Please login first","warning")
        return redirect(url_for("login"))
    user_id = session["user_id"]
    cart_item = Cart.query.filter_by(user_id=user_id, cake_id=cake_id).first()
    if cart_item:
        cart_item.quantity += 1
    else:
        cart_item = Cart(user_id=user_id, cake_id=cake_id, quantity=1)
        db.session.add(cart_item)
    db.session.commit()
    flash("Added to cart","success")
    return redirect(url_for("home"))

@app.route("/cart")
def view_cart():
    if not session.get("user_id"):
        flash("Please login to view cart","warning")
        return redirect(url_for("login"))
    user_id = session["user_id"]
    items = []
    total = 0.0
    cart_items = Cart.query.filter_by(user_id=user_id).all()
    for ci in cart_items:
        subtotal = ci.quantity * ci.cake.price
        items.append({"id":ci.id, "cake":ci.cake, "quantity":ci.quantity, "subtotal":subtotal})
        total += subtotal
    return render_template("cart.html", items=items, total=total)

@app.route("/remove_from_cart/<int:item_id>")
def remove_from_cart(item_id):
    ci = Cart.query.get_or_404(item_id)
    if session.get("user_id") != ci.user_id and not session.get("is_admin"):
        flash("Not allowed","danger")
        return redirect(url_for("view_cart"))
    db.session.delete(ci)
    db.session.commit()
    flash("Removed from cart","info")
    return redirect(url_for("view_cart"))

@app.route("/checkout")
def checkout():
    if not session.get("user_id"):
        flash("Please login to checkout.", "warning")
        return redirect(url_for("login"))
    user_id = session["user_id"]
    cart_items = Cart.query.filter_by(user_id=user_id).all()
    if not cart_items:
        flash("Cart is empty","info")
        return redirect(url_for("home"))
    total = sum(ci.quantity * ci.cake.price for ci in cart_items)
    order = Order(user_id=user_id, total=total)
    db.session.add(order)
    db.session.commit()
    for ci in cart_items:
        oi = OrderItem(order_id=order.id, cake_id=ci.cake_id, quantity=ci.quantity, price=ci.cake.price)
        db.session.add(oi)
        db.session.delete(ci)
    db.session.commit()
    flash("✅ Order placed successfully!", "success")
    return redirect(url_for("home"))

# serve uploaded images
@app.route('/static/uploads/<path:filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        if not User.query.filter_by(username='admin').first():
            admin = User(username='admin')
            admin.set_password('admin')
            db.session.add(admin)
            db.session.commit()
    app.run(debug=True)
