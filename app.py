import MySQLdb
import io
import datetime
import random
from datetime import datetime, timedelta
from flask import Flask, render_template, request, jsonify, redirect, url_for, flash

from flask import (
    Flask, jsonify, render_template, request, redirect,
    session, url_for, flash, send_file
)

from flask_mysqldb import MySQL
from MySQLdb.cursors import DictCursor
from fpdf import FPDF

app = Flask(__name__)
app.secret_key = "inventory_secret"

# ================= MYSQL CONFIG =================
app.config['MYSQL_HOST'] = 'localhost'
app.config['MYSQL_USER'] = 'root'
app.config['MYSQL_PASSWORD'] = 'Root@123'
app.config['MYSQL_DB'] = 'inventory_db'
app.config['MYSQL_PORT'] = 3307

mysql = MySQL(app)

# ================= INDEX =================
@app.route("/")
def index():
    return render_template("index.html")

# ================= USER LOGIN =================
@app.route("/login", methods=["GET", "POST"])
def user_login():
    if request.method == "POST":
        email = request.form.get("email")
        password = request.form.get("password")

        cur = mysql.connection.cursor()
        cur.execute(
            "SELECT id FROM users WHERE email=%s AND password=%s",
            (email, password)
        )
        user = cur.fetchone()
        cur.close()

        if user:
            session.clear()
            session["user_id"] = user[0]
            session["role"] = "user"
            return redirect(url_for("user_dashboard"))
        else:
            flash("Invalid email or password", "danger")

    return render_template("user_login.html")

# ================= ADMIN LOGIN =================
@app.route("/admin-login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        admin_id = request.form.get("admin_id")
        password = request.form.get("password")

        cur = mysql.connection.cursor()
        cur.execute(
            "SELECT id FROM admins WHERE username=%s AND password=%s",
            (admin_id, password)
        )
        admin = cur.fetchone()
        cur.close()

        if admin:
            session.clear()
            session["admin_id"] = admin[0]
            session["role"] = "admin"
            return redirect(url_for("admin_dashboard"))
        else:
            flash("Invalid admin credentials", "danger")

    return render_template("admin_login.html")


# ================= USER DASHBOARD =================
@app.route("/user_dashboard")
def user_dashboard():
    if 'role' not in session or session['role'] != "user":
        return redirect(url_for("user_login"))

    cur = mysql.connection.cursor()

    cur.execute("SELECT COUNT(*) FROM products")
    total_products = cur.fetchone()[0]

    cur.execute("SELECT SUM(stock) FROM products")
    total_stock = cur.fetchone()[0] or 0

    user_id = session.get("user_id")
    cur.execute("SELECT COUNT(*) FROM orders WHERE user_id=%s", (user_id,))
    total_orders = cur.fetchone()[0]

    cur.close()

    return render_template(
        "user_dashboard.html",
        total_products=total_products,
        total_stock=total_stock,
        total_orders=total_orders
    )


# ================= VIEW PRODUCTS =================
@app.route("/view_products")
def view_products():

    if 'role' not in session:
        return redirect(url_for("user_login"))

    search = request.args.get("search")
    category = request.args.get("category")

    cur = mysql.connection.cursor()

    # Base query
    query = "SELECT id, name, category, price, stock FROM products WHERE 1=1"
    params = []

    # Search by product name
    if search:
        query += " AND name LIKE %s"
        params.append(f"%{search}%")

    # Filter by category
    if category:
        query += " AND category = %s"
        params.append(category)

    cur.execute(query, tuple(params))
    products = cur.fetchall()

    # For category dropdown
    cur.execute("SELECT DISTINCT category FROM products")
    categories = cur.fetchall()

    cur.close()

    return render_template(
        "view_products.html",
        products=products,
        categories=categories,
        search=search,
        selected_category=category
    )


 # ================= ADD PRODUCT =================
@app.route("/add_product", methods=["POST"])
def add_product():
    # Get form fields
    name = request.form["name"]
    category = request.form["category"]
    price = request.form["price"]
    stock = request.form["stock"]

    cur = mysql.connection.cursor()
    cur.execute(
        "INSERT INTO products (name, category, price, stock) VALUES (%s, %s, %s, %s)",
        (name, category, price, stock)
    )
    mysql.connection.commit()
    cur.close()

    return redirect(url_for("manage_products"))

# ================= DELETE PRODUCT =================
@app.route("/delete_product/<int:product_id>")
def delete_product(product_id):
    if session.get('role') != "admin":
        return redirect(url_for("admin_login"))

    cur = mysql.connection.cursor()
    cur.execute("DELETE FROM products WHERE id=%s", (product_id,))
    mysql.connection.commit()
    cur.close()

    return redirect(url_for("manage_products"))

# ================= STOCK STATUS =================
from MySQLdb.cursors import DictCursor

@app.route("/stock_status")
def stock_status():

    if 'role' not in session or session['role'] not in ("user", "admin"):
        return redirect(url_for("user_login"))

    cur = mysql.connection.cursor(DictCursor)
    cur.execute("SELECT id, name, category, stock FROM products")
    products = cur.fetchall()
    cur.close()

    return render_template("stock_status.html", products=products)



# ================= USER ORDERS =================
from MySQLdb.cursors import DictCursor

@app.route("/orders")
def orders():
    if 'role' not in session:
        return redirect(url_for("user_login"))

    cur = mysql.connection.cursor(DictCursor)

    if session['role'] == "admin":
        cur.execute("""
            SELECT o.id,
                   u.username,
                   p.name AS product_name,
                   p.category,
                   o.quantity,
                   o.status,
                   o.order_date
            FROM orders o
            JOIN users u ON o.user_id = u.id
            JOIN products p ON o.product_id = p.id
            ORDER BY o.order_date DESC
        """)
    else:
        cur.execute("""
            SELECT o.id,
                   p.name AS product_name,
                   p.category,
                   o.quantity,
                   o.status,
                   o.order_date
            FROM orders o
            JOIN products p ON o.product_id = p.id
            WHERE o.user_id = %s
            ORDER BY o.order_date DESC
        """, (session['user_id'],))

    orders = cur.fetchall()

    # Products list (needed for order form)
    cur.execute("SELECT id, name, category FROM products")
    products = cur.fetchall()

    cur.close()

    return render_template(
        "orders.html",
        orders=orders,
        products=products,
        role=session['role']
    )

 # ================= ORDERS PLACED =================
@app.route("/place-order", methods=["POST"])
def place_order():
    if session.get("role") != "user":
        return redirect(url_for("user_login"))

    product_id = request.form.get("product_id")
    quantity = int(request.form.get("quantity"))
    user_id = session.get("user_id")

    cur = mysql.connection.cursor()

    # Check stock
    cur.execute("SELECT stock FROM products WHERE id=%s", (product_id,))
    product = cur.fetchone()

    if not product or product[0] < quantity:
        cur.close()
        flash("Insufficient stock", "danger")
        return redirect(url_for("orders"))

    # Insert order
    cur.execute("""
        INSERT INTO orders (user_id, product_id, quantity, status)
        VALUES (%s, %s, %s, 'Pending')
    """, (user_id, product_id, quantity))

    # Reduce stock
    cur.execute("""
        UPDATE products SET stock = stock - %s WHERE id = %s
    """, (quantity, product_id))

    mysql.connection.commit()
    cur.close()

    flash("Order placed successfully", "success")
    return redirect(url_for("orders"))

# ================= USER MARKED ORDERS =================
@app.route("/update-order-status/<int:order_id>", methods=["POST"])
def update_order_status(order_id):
    if session.get("role") != "admin":
        return redirect(url_for("orders"))

    status = request.form["status"]

    if status not in ["Pending", "Delivered", "Cancelled"]:
        return redirect(url_for("orders"))

    cur = mysql.connection.cursor()
    cur.execute(
        "UPDATE orders SET status=%s WHERE id=%s",
        (status, order_id)
    )
    mysql.connection.commit()
    cur.close()

    return redirect(url_for("orders"))

# ================= ADMIN DASHBOARD =================

from flask import session, redirect, url_for, render_template
import datetime

@app.route("/admin_dashboard")
def admin_dashboard():
    # Only allow admin role
    if 'role' not in session or session['role'] != "admin":
        return redirect(url_for("admin_login"))

    cur = mysql.connection.cursor()

    # Total products count
    cur.execute("SELECT COUNT(*) FROM products")
    total_products = cur.fetchone()[0]

    # Total users count
    cur.execute("SELECT COUNT(*) FROM users")
    total_users = cur.fetchone()[0]

    # Total stock available (sum of all stock values)
    cur.execute("SELECT SUM(stock) FROM products")
    total_stock = cur.fetchone()[0] or 0  # handle NULL

    # Sales today (orders placed today)
    today = datetime.date.today()
    cur.execute("""
        SELECT COUNT(*) FROM orders
        WHERE DATE(order_date) = %s
    """, (today,))
    sales_today = cur.fetchone()[0]

    cur.close()

    return render_template("admin_dashboard.html",
                           total_products=total_products,
                           total_users=total_users,
                           total_stock=total_stock,
                           sales_today=sales_today)

# ================= MANAGE PRODUCTS =================

@app.route("/manage_products", methods=["GET", "POST"])
def manage_products():
    if session.get('role') != "admin":
        return redirect(url_for("admin_login"))

    cur = mysql.connection.cursor()

    if request.method == "POST":
        cur.execute("""
            INSERT INTO products (name, category, price, stock)
            VALUES (%s, %s, %s, %s)
        """, (
            request.form["name"],
            request.form["category"],
            request.form["price"],
            request.form["stock"]
        ))
        mysql.connection.commit()

    cur.execute("SELECT id, name, category, price, stock FROM products")
    products = cur.fetchall()
    cur.close()

    return render_template("manage_products.html", products=products)

# ================= EDIT PRODUCTS =================

@app.route("/edit_product/<int:product_id>", methods=["GET", "POST"])
def edit_product(product_id):

    if session.get('role') != "admin":
        return redirect(url_for("user_login"))

    cur = mysql.connection.cursor()

    if request.method == "POST":
        cur.execute("""
            UPDATE products
            SET name=%s, category=%s, price=%s, stock=%s
            WHERE id=%s
        """, (
            request.form['name'],
            request.form['category'],
            request.form['price'],
            request.form['stock'],
            product_id
        ))
        mysql.connection.commit()
        cur.close()
        return redirect(url_for("manage_products"))

    cur.execute(
        "SELECT id, name, category, price, stock FROM products WHERE id=%s",
        (product_id,)
    )
    product = cur.fetchone()
    cur.close()

    return render_template("edit_product.html", product=product)

# ================= SALES REPORTS =================
@app.route('/sales_report', methods=['GET', 'POST'])
def sales_report():
    if session.get("role") != "admin":
        return redirect(url_for("admin_login"))

    cur = mysql.connection.cursor()

    if request.method == "POST":
        from_date = request.form.get("from_date")
        to_date = request.form.get("to_date")

        cur.execute("""
            SELECT 
                p.name AS product_name,
                o.quantity,
                p.price,
                (o.quantity * p.price) AS total,
                o.order_date
            FROM orders o
            JOIN products p ON o.product_id = p.id
            WHERE o.status = 'Delivered'
              AND DATE(o.order_date) BETWEEN %s AND %s
            ORDER BY o.order_date DESC
        """, (from_date, to_date))
    else:
        cur.execute("""
            SELECT 
                p.name AS product_name,
                o.quantity,
                p.price,
                (o.quantity * p.price) AS total,
                o.order_date
            FROM orders o
            JOIN products p ON o.product_id = p.id
            WHERE o.status = 'Delivered'
            ORDER BY o.order_date DESC
        """)

    sales = cur.fetchall()
    cur.close()

    total_sales = sum(float(row[3]) for row in sales)

    return render_template(
        "sales_report.html",
        sales=sales,
        total_sales=total_sales
    )

# ================= EXPORT REPORTS =================
@app.route('/export_sales_pdf')
def export_sales_pdf():
    if session.get("role") != "admin":
        return redirect(url_for("admin_login"))

    import io
    from fpdf import FPDF
    from flask import send_file

    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT 
            p.name,
            o.quantity,
            p.price,
            (o.quantity * p.price) AS total,
            o.order_date
        FROM orders o
        JOIN products p ON o.product_id = p.id
        WHERE o.status = 'Delivered'
        ORDER BY o.order_date DESC
    """)
    sales = cur.fetchall()
    cur.close()

    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.set_font("Arial", "B", 14)

    # Title
    pdf.cell(0, 10, "Inventory Management System", ln=True, align="C")
    pdf.set_font("Arial", "", 12)
    pdf.cell(0, 8, "Sales Report", ln=True, align="C")
    pdf.ln(6)

    # Table Header
    pdf.set_font("Arial", "B", 10)
    pdf.cell(50, 9, "Product", 1)
    pdf.cell(15, 9, "Qty", 1, align="C")
    pdf.cell(30, 9, "Price (INR)", 1, align="C")
    pdf.cell(30, 9, "Total (INR)", 1, align="C")
    pdf.cell(35, 9, "Date", 1, align="C")
    pdf.ln()

    pdf.set_font("Arial", "", 10)
    grand_total = 0

    for row in sales:
        pdf.cell(50, 9, str(row[0]), 1)
        pdf.cell(15, 9, str(row[1]), 1, align="C")
        pdf.cell(30, 9, f"{row[2]:.2f}", 1, align="R")
        pdf.cell(30, 9, f"{row[3]:.2f}", 1, align="R")
        pdf.cell(35, 9, row[4].strftime("%d-%m-%Y"), 1)
        pdf.ln()
        grand_total += float(row[3])

    pdf.ln(4)
    pdf.set_font("Arial", "B", 12)
    pdf.cell(95, 10, "Grand Total", 1)
    pdf.cell(30, 10, f"INR {grand_total:.2f}", 1, align="R")

    pdf_bytes = pdf.output(dest="S")
    return send_file(
        io.BytesIO(pdf_bytes),
        as_attachment=True,
        download_name="Sales_Report.pdf",
        mimetype="application/pdf"
    )


# ================= STOCK IN =================
@app.route("/stock_in", methods=["GET", "POST"])
def stock_in():
    # Allow only admin
    if session.get("role") != "admin":
        return redirect(url_for("admin_login"))

    cur = mysql.connection.cursor()

    if request.method == "POST":
        product_id = request.form["product"]
        supplier = request.form["supplier"]
        quantity = int(request.form["quantity"])
        date = request.form["date"]

        # Increase stock
        cur.execute(
            "UPDATE products SET stock = stock + %s WHERE id = %s",
            (quantity, product_id)
        )

        mysql.connection.commit()
        cur.close()

        return redirect(url_for("manage_products"))

    # GET request → fetch products
    cur.execute("SELECT id, name FROM products")
    products = cur.fetchall()
    cur.close()

    return render_template("stock_in.html", products=products)


# ================= STOCK OUT =================
@app.route("/stock_out", methods=["GET", "POST"])
def stock_out():
    # Allow only admin
    if session.get("role") != "admin":
        return redirect(url_for("admin_login"))

    cur = mysql.connection.cursor()

    if request.method == "POST":
        product_id = request.form["product"]
        quantity = int(request.form["quantity"])

        # Decrease stock (with safety check)
        cur.execute(
            "UPDATE products SET stock = stock - %s WHERE id = %s AND stock >= %s",
            (quantity, product_id, quantity)
        )

        mysql.connection.commit()
        cur.close()

        return redirect(url_for("manage_products"))

    # GET request → fetch products
    cur.execute("SELECT id, name FROM products")
    products = cur.fetchall()
    cur.close()

    return render_template("stock_out.html", products=products)

# ================= REGISTER ===============
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("user_id")
        full_name = request.form.get("name")
        email = request.form.get("email")
        password = request.form.get("password")
        confirm_password = request.form.get("confirm_password")

        # Check empty fields
        if not all([username, full_name, email, password, confirm_password]):
            flash("All fields are required", "danger")
            return render_template("register.html")

        # Password match check
        if password != confirm_password:
            flash("Passwords do not match", "danger")
            return render_template("register.html")

        cur = mysql.connection.cursor()

        # Check duplicate email
        cur.execute("SELECT id FROM users WHERE email=%s", (email,))
        existing_user = cur.fetchone()

        if existing_user:
            cur.close()
            flash("Email already registered", "warning")
            return render_template("register.html")

        # Insert user
        cur.execute(
            "INSERT INTO users (username, full_name, email, password) VALUES (%s, %s, %s, %s)",
            (username, full_name, email, password)
        )
        mysql.connection.commit()
        cur.close()

        flash("Registration successful! Please login.", "success")
        return redirect("/login")

    return render_template("register.html")

# ================= FORGOT PASSWORD =================
@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        email = request.form.get("email")

        # generate temporary OTP
        otp = "123456"

        # store OTP in session (NO EXPIRY)
        session["otp"] = otp
        session["otp_verified"] = False
        session["email"] = email

        print("TEMP OTP:", otp)  # for testing only

        flash("OTP generated successfully", "success")

    return render_template("forgot_password.html")

# ================= VERIFY OTP =================
@app.route("/verify-otp", methods=["POST"])
def verify_otp():
    data = request.get_json()
    otp = data.get("otp")

    if "otp" not in session:
        return {"success": False, "message": "OTP not found"}

    if otp == session["otp"]:
        session["otp_verified"] = True
        return {"success": True}

    return {"success": False, "message": "Invalid OTP"}

# ================= RESET PASSWORD =================
@app.route("/reset-password", methods=["POST"])
def reset_password():
    if not session.get("otp_verified"):
        flash("Verify OTP first", "danger")
        return redirect("/forgot-password")

    new_password = request.form["new_password"]
    confirm_password = request.form["confirm_password"]

    if new_password != confirm_password:
        flash("Passwords do not match", "danger")
        return redirect("/forgot-password")

    email = session.get("email")

    cur = mysql.connection.cursor()
    cur.execute(
        "UPDATE users SET password=%s WHERE email=%s",
        (new_password, email)
    )
    mysql.connection.commit()
    cur.close()

    session.clear()
    flash("Password updated successfully", "success")
    return redirect("/login")

# ================= LOGOUT =================
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(debug=True)

