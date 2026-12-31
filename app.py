
from flask import (
    Flask, render_template, request,
    redirect, url_for, flash, session
)
from werkzeug.security import (
    check_password_hash,
    generate_password_hash
)
from functools import wraps
from db import get_db_connection

app = Flask(__name__)
app.secret_key = "replace_with_a_long_random_secret_key"


# =====================================================
# DATABASE HELPERS
# =====================================================

def fetch_all(sql, params=()):
    connection = get_db_connection()

    if connection is None:
        return []

    cursor = None

    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(sql, params)
        return cursor.fetchall()

    except Exception as e:
        print("Database Error:", e)
        return []

    finally:
        if cursor:
            cursor.close()
        connection.close()


def fetch_one(sql, params=()):
    connection = get_db_connection()

    if connection is None:
        return None

    cursor = None

    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(sql, params)
        return cursor.fetchone()

    except Exception as e:
        print("Database Error:", e)
        return None

    finally:
        if cursor:
            cursor.close()
        connection.close()


def execute_query(sql, params=()):
    connection = get_db_connection()

    if connection is None:
        return False

    cursor = None

    try:
        cursor = connection.cursor()
        cursor.execute(sql, params)
        connection.commit()
        return True

    except Exception as e:
        connection.rollback()
        print("Database Error:", e)
        return False

    finally:
        if cursor:
            cursor.close()
        connection.close()


# =====================================================
# LOGIN PROTECTION
# =====================================================

def login_required(func):
    @wraps(func)
    def wrapper(*args, **kwargs):

        if "user_id" not in session:
            flash("Please login first.", "error")
            return redirect(url_for("home"))

        return func(*args, **kwargs)

    return wrapper


# =====================================================
# LOGIN
# =====================================================

@app.route("/", methods=["GET", "POST"], endpoint="home")
@app.route("/login", methods=["GET", "POST"], endpoint="login")
def login_page():

    if "user_id" in session:
        return redirect(url_for("dashboard"))

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if not username or not password:
            flash("Please enter username and password.", "error")
            return render_template("login.html")

        user = fetch_one(
            """
            SELECT user_id, username, password, role
            FROM users
            WHERE username = %s
            """,
            (username,)
        )

        if user and check_password_hash(user["password"], password):

            session["user_id"] = user["user_id"]
            session["username"] = user["username"]
            session["role"] = user["role"]

            flash("Login successful.", "success")
            return redirect(url_for("dashboard"))

        flash("Invalid username or password.", "error")

    return render_template("login.html")


# =====================================================
# USER REGISTRATION
# =====================================================

@app.route("/register", methods=["GET", "POST"])
def register():

    if "user_id" in session:
        return redirect(url_for("dashboard"))

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not username or not password or not confirm_password:
            flash("All fields are required.", "error")
            return render_template("register.html")

        if len(username) < 3 or len(username) > 50:
            flash("Username must contain 3 to 50 characters.", "error")
            return render_template("register.html")

        if len(password) < 6:
            flash("Password must contain at least 6 characters.", "error")
            return render_template("register.html")

        if password != confirm_password:
            flash("Passwords do not match.", "error")
            return render_template("register.html")

        existing_user = fetch_one(
            "SELECT user_id FROM users WHERE username = %s",
            (username,)
        )

        if existing_user:
            flash("Username already exists. Choose another.", "error")
            return render_template("register.html")

        hashed_password = generate_password_hash(password)

        success = execute_query(
            """
            INSERT INTO users (username, password, role)
            VALUES (%s, %s, %s)
            """,
            (username, hashed_password, "user")
        )

        if success:
            flash("Account created successfully. Please login.", "success")
            return redirect(url_for("home"))

        flash("Registration failed. Please try again.", "error")

    return render_template("register.html")


# =====================================================
# REGISTRATION TEST
# =====================================================

@app.route("/register-test")
def register_test():
    return "Registration route is working!"


# =====================================================
# LOGOUT
# =====================================================

@app.route("/logout", methods=["GET", "POST"])
@login_required
def logout():

    session.clear()
    flash("You have been logged out.", "success")

    return redirect(url_for("home"))


# =====================================================
# DASHBOARD
# =====================================================

@app.route("/dashboard", methods=["GET"])
@login_required
def dashboard():

    total_products = fetch_one(
        "SELECT COUNT(*) AS total FROM products"
    )

    total_categories = fetch_one(
        "SELECT COUNT(*) AS total FROM categories"
    )

    total_suppliers = fetch_one(
        "SELECT COUNT(*) AS total FROM suppliers"
    )

    total_sales = fetch_one(
        "SELECT COUNT(*) AS total FROM sales"
    )

    stock_value = fetch_one(
        """
        SELECT COALESCE(SUM(price * quantity), 0) AS total
        FROM products
        """
    )

    low_stock = fetch_all(
        """
        SELECT *
        FROM products
        WHERE quantity <= reorder_level
        ORDER BY quantity ASC
        """
    )

    recent_products = fetch_all(
        """
        SELECT p.*, c.category_name
        FROM products p
        LEFT JOIN categories c
        ON p.category_id = c.category_id
        ORDER BY p.product_id DESC
        LIMIT 5
        """
    )

    return render_template(
        "dashboard.html",
        total_products=total_products["total"] if total_products else 0,
        total_categories=total_categories["total"] if total_categories else 0,
        total_suppliers=total_suppliers["total"] if total_suppliers else 0,
        total_sales=total_sales["total"] if total_sales else 0,
        stock_value=stock_value["total"] if stock_value else 0,
        low_stock=low_stock,
        recent_products=recent_products
    )


# =====================================================
# PRODUCTS
# =====================================================

@app.route("/products")
@login_required
def products_page():

    products = fetch_all(
        """
        SELECT p.*, c.category_name
        FROM products p
        LEFT JOIN categories c
        ON p.category_id = c.category_id
        ORDER BY p.product_id DESC
        """
    )

    return render_template("products.html", products=products)


@app.route("/add-product", methods=["GET", "POST"])
@login_required
def add_product():

    categories = fetch_all(
        "SELECT * FROM categories ORDER BY category_name"
    )

    if request.method == "POST":

        product_name = request.form.get("product_name", "").strip()
        category_id = request.form.get("category_id")
        price = request.form.get("price")
        quantity = request.form.get("quantity")
        reorder_level = request.form.get("reorder_level", 5)
        description = request.form.get("description", "")

        if not product_name or not category_id or not price or quantity is None:
            flash("Please fill in all required product fields.", "error")
            return redirect(url_for("products_page"))

        try:
            price = float(price)
            quantity = int(quantity)
            reorder_level = int(reorder_level)

            if price < 0 or quantity < 0 or reorder_level < 0:
                raise ValueError

        except (TypeError, ValueError):
            flash("Enter valid non-negative product values.", "error")
            return redirect(url_for("products_page"))

        success = execute_query(
            """
            INSERT INTO products
            (product_name, category_id, price, quantity, reorder_level, description)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                product_name,
                category_id,
                price,
                quantity,
                reorder_level,
                description
            )
        )

        if success:
            flash("Product added successfully.", "success")
        else:
            flash("Could not add product. Check your database tables.", "error")

        return redirect(url_for("products_page"))

    return render_template(
        "products.html",
        products=fetch_all(
            """
            SELECT p.*, c.category_name
            FROM products p
            LEFT JOIN categories c ON p.category_id = c.category_id
            ORDER BY p.product_id DESC
            """
        ),
        categories=categories
    )


@app.route("/edit-product/<int:product_id>", methods=["GET", "POST"])
@login_required
def edit_product(product_id):

    product = fetch_one(
        "SELECT * FROM products WHERE product_id = %s",
        (product_id,)
    )

    if not product:
        flash("Product not found.", "error")
        return redirect(url_for("products_page"))

    categories = fetch_all(
        "SELECT * FROM categories ORDER BY category_name"
    )

    if request.method == "POST":

        product_name = request.form.get("product_name", "").strip()
        category_id = request.form.get("category_id")
        price = request.form.get("price")
        quantity = request.form.get("quantity")
        reorder_level = request.form.get("reorder_level", 5)
        description = request.form.get("description", "")

        try:
            price = float(price)
            quantity = int(quantity)
            reorder_level = int(reorder_level)

            if not product_name or price < 0 or quantity < 0 or reorder_level < 0:
                raise ValueError

        except (TypeError, ValueError):
            flash("Enter valid product details.", "error")
            return redirect(url_for("edit_product", product_id=product_id))

        success = execute_query(
            """
            UPDATE products
            SET product_name=%s, category_id=%s, price=%s,
                quantity=%s, reorder_level=%s, description=%s
            WHERE product_id=%s
            """,
            (
                product_name,
                category_id,
                price,
                quantity,
                reorder_level,
                description,
                product_id
            )
        )

        if success:
            flash("Product updated successfully.", "success")
        else:
            flash("Could not update product.", "error")

        return redirect(url_for("products_page"))

    return render_template(
        "edit_product.html",
        product=product,
        categories=categories
    )


@app.route("/delete-product/<int:product_id>", methods=["GET", "POST"])
@login_required
def delete_product(product_id):

    success = execute_query(
        "DELETE FROM products WHERE product_id = %s",
        (product_id,)
    )

    if success:
        flash("Product deleted successfully.", "success")
    else:
        flash(
            "Could not delete product. It may be used in a sale or purchase.",
            "error"
        )

    return redirect(url_for("products_page"))


# =====================================================
# CATEGORIES
# =====================================================

@app.route("/categories")
@login_required
def categories_page():

    categories = fetch_all(
        "SELECT * FROM categories ORDER BY category_id DESC"
    )

    return render_template(
        "categories.html",
        categories=categories
    )


@app.route("/add-category", methods=["GET", "POST"])
@login_required
def add_category():

    if request.method == "POST":

        category_name = request.form.get("category_name", "").strip()
        description = request.form.get("description", "")

        if not category_name:
            flash("Category name is required.", "error")
            return redirect(url_for("categories_page"))

        success = execute_query(
            """
            INSERT INTO categories (category_name, description)
            VALUES (%s, %s)
            """,
            (category_name, description)
        )

        if success:
            flash("Category added successfully.", "success")
        else:
            flash(
                "Could not add category. Check whether the name already exists.",
                "error"
            )

        return redirect(url_for("categories_page"))

    return render_template(
        "categories.html",
        categories=fetch_all("SELECT * FROM categories")
    )


@app.route("/edit-category/<int:category_id>", methods=["GET", "POST"])
@login_required
def edit_category(category_id):

    category = fetch_one(
        "SELECT * FROM categories WHERE category_id = %s",
        (category_id,)
    )

    if not category:
        flash("Category not found.", "error")
        return redirect(url_for("categories_page"))

    if request.method == "POST":

        category_name = request.form.get("category_name", "").strip()
        description = request.form.get("description", "")

        if not category_name:
            flash("Category name is required.", "error")
            return redirect(url_for("edit_category", category_id=category_id))

        success = execute_query(
            """
            UPDATE categories
            SET category_name=%s, description=%s
            WHERE category_id=%s
            """,
            (category_name, description, category_id)
        )

        if success:
            flash("Category updated successfully.", "success")
        else:
            flash("Could not update category.", "error")

        return redirect(url_for("categories_page"))

    return render_template(
        "edit_category.html",
        category=category
    )


@app.route("/delete-category/<int:category_id>", methods=["GET", "POST"])
@login_required
def delete_category(category_id):

    success = execute_query(
        "DELETE FROM categories WHERE category_id = %s",
        (category_id,)
    )

    if success:
        flash("Category deleted successfully.", "success")
    else:
        flash("Could not delete category. Products may belong to it.", "error")

    return redirect(url_for("categories_page"))


# =====================================================
# SUPPLIERS
# =====================================================

@app.route("/suppliers")
@login_required
def suppliers_page():

    suppliers = fetch_all(
        "SELECT * FROM suppliers ORDER BY supplier_id DESC"
    )

    return render_template(
        "suppliers.html",
        suppliers=suppliers
    )


@app.route("/add-supplier", methods=["GET", "POST"])
@login_required
def add_supplier():

    if request.method == "POST":

        supplier_name = request.form.get("supplier_name", "").strip()
        contact_person = request.form.get("contact_person", "")
        phone = request.form.get("phone", "")
        email = request.form.get("email", "")
        address = request.form.get("address", "")

        if not supplier_name:
            flash("Supplier name is required.", "error")
            return redirect(url_for("suppliers_page"))

        success = execute_query(
            """
            INSERT INTO suppliers
            (supplier_name, contact_person, phone, email, address)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (
                supplier_name,
                contact_person,
                phone,
                email,
                address
            )
        )

        if success:
            flash("Supplier added successfully.", "success")
        else:
            flash("Could not add supplier.", "error")

        return redirect(url_for("suppliers_page"))

    return render_template(
        "suppliers.html",
        suppliers=fetch_all("SELECT * FROM suppliers")
    )


# =====================================================
# PURCHASES
# =====================================================

@app.route("/purchases")
@login_required
def purchases_page():

    purchases = fetch_all(
        """
        SELECT p.*, s.supplier_name
        FROM purchases p
        LEFT JOIN suppliers s ON p.supplier_id = s.supplier_id
        ORDER BY p.purchase_id DESC
        """
    )

    return render_template(
        "purchases.html",
        purchases=purchases
    )


@app.route("/add-purchase", methods=["GET", "POST"])
@login_required
def add_purchase():

    suppliers = fetch_all(
        "SELECT * FROM suppliers ORDER BY supplier_name"
    )

    products = fetch_all(
        "SELECT * FROM products ORDER BY product_name"
    )

    if request.method == "POST":

        supplier_id = request.form.get("supplier_id")
        product_id = request.form.get("product_id")
        quantity = request.form.get("quantity")
        unit_price = request.form.get("unit_price")

        try:
            quantity = int(quantity)
            unit_price = float(unit_price)

            if quantity <= 0 or unit_price < 0:
                raise ValueError

        except (TypeError, ValueError):
            flash("Enter a valid purchase quantity and price.", "error")
            return redirect(url_for("add_purchase"))

        connection = get_db_connection()

        if connection is None:
            flash("Database connection failed.", "error")
            return redirect(url_for("purchases_page"))

        cursor = None

        try:
            cursor = connection.cursor()

            total_amount = quantity * unit_price

            cursor.execute(
                """
                INSERT INTO purchases (supplier_id, total_amount)
                VALUES (%s, %s)
                """,
                (supplier_id, total_amount)
            )

            purchase_id = cursor.lastrowid

            cursor.execute(
                """
                INSERT INTO purchase_items
                (purchase_id, product_id, quantity, unit_price)
                VALUES (%s, %s, %s, %s)
                """,
                (purchase_id, product_id, quantity, unit_price)
            )

            cursor.execute(
                """
                UPDATE products
                SET quantity = quantity + %s
                WHERE product_id = %s
                """,
                (quantity, product_id)
            )

            connection.commit()
            flash("Purchase recorded successfully.", "success")

        except Exception as e:
            connection.rollback()
            print("Purchase Error:", e)
            flash(
                "Could not record purchase. Check your database structure.",
                "error"
            )

        finally:
            if cursor:
                cursor.close()
            connection.close()

        return redirect(url_for("purchases_page"))

    return render_template(
        "add_purchase.html",
        suppliers=suppliers,
        products=products
    )


# =====================================================
# SALES
# =====================================================

@app.route("/sales")
@login_required
def sales_page():

    sales = fetch_all(
        """
        SELECT *
        FROM sales
        ORDER BY sale_id DESC
        """
    )

    return render_template(
        "sales.html",
        sales=sales
    )


@app.route("/add-sale", methods=["GET", "POST"])
@login_required
def add_sale():

    products = fetch_all(
        "SELECT * FROM products ORDER BY product_name"
    )

    if request.method == "POST":

        product_id = request.form.get("product_id")
        quantity = request.form.get("quantity")

        try:
            quantity = int(quantity)

            if quantity <= 0:
                raise ValueError

        except (TypeError, ValueError):
            flash("Enter a valid sale quantity.", "error")
            return redirect(url_for("add_sale"))

        connection = get_db_connection()

        if connection is None:
            flash("Database connection failed.", "error")
            return redirect(url_for("sales_page"))

        cursor = None

        try:
            cursor = connection.cursor(dictionary=True)

            cursor.execute(
                """
                SELECT product_id, price, quantity
                FROM products
                WHERE product_id = %s
                FOR UPDATE
                """,
                (product_id,)
            )

            product = cursor.fetchone()

            if not product:
                connection.rollback()
                flash("Product not found.", "error")
                return redirect(url_for("add_sale"))

            if product["quantity"] < quantity:
                connection.rollback()
                flash("Insufficient stock.", "error")
                return redirect(url_for("add_sale"))

            unit_price = float(product["price"])
            total_amount = unit_price * quantity

            cursor.execute(
                """
                INSERT INTO sales (total_amount)
                VALUES (%s)
                """,
                (total_amount,)
            )

            sale_id = cursor.lastrowid

            cursor.execute(
                """
                INSERT INTO sale_items
                (sale_id, product_id, quantity, unit_price)
                VALUES (%s, %s, %s, %s)
                """,
                (sale_id, product_id, quantity, unit_price)
            )

            cursor.execute(
                """
                UPDATE products
                SET quantity = quantity - %s
                WHERE product_id = %s
                """,
                (quantity, product_id)
            )

            connection.commit()
            flash("Sale recorded successfully.", "success")

        except Exception as e:
            connection.rollback()
            print("Sales Error:", e)
            flash(
                "Could not record sale. Check your database structure.",
                "error"
            )

        finally:
            if cursor:
                cursor.close()
            connection.close()

        return redirect(url_for("sales_page"))

    return render_template(
        "add_sale.html",
        products=products
    )


@app.route("/sale-details/<int:sale_id>")
@login_required
def sale_details(sale_id):

    sale = fetch_one(
        "SELECT * FROM sales WHERE sale_id = %s",
        (sale_id,)
    )

    if not sale:
        flash("Sale not found.", "error")
        return redirect(url_for("sales_page"))

    sale_items = fetch_all(
        """
        SELECT si.*, p.product_name
        FROM sale_items si
        LEFT JOIN products p ON si.product_id = p.product_id
        WHERE si.sale_id = %s
        """,
        (sale_id,)
    )

    return render_template(
        "sale_details.html",
        sale=sale,
        sale_items=sale_items
    )


# =====================================================
# RUN APPLICATION
# =====================================================

if __name__ == "__main__":

    print("\n========== REGISTERED ROUTES ==========")

    for rule in app.url_map.iter_rules():
        print(
            "URL:", rule.rule,
            "| ENDPOINT:", rule.endpoint,
            "| METHODS:", rule.methods
        )

    print("=======================================\n")

    app.run(
        host="127.0.0.1",
        port=5001,
        debug=True,
        use_reloader=False
    )
