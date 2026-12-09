import sqlite3

conn = sqlite3.connect("sample.db")
c = conn.cursor()
c.executescript(
    """
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY,
    name TEXT
);
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY,
    name TEXT,
    price REAL,
    category_id INTEGER,
    FOREIGN KEY(category_id) REFERENCES categories(id)
);
CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY,
    name TEXT,
    city TEXT
);
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER,
    order_date TEXT,
    FOREIGN KEY(customer_id) REFERENCES customers(id)
);
CREATE TABLE IF NOT EXISTS order_items (
    id INTEGER PRIMARY KEY,
    order_id INTEGER,
    product_id INTEGER,
    qty INTEGER,
    FOREIGN KEY(order_id) REFERENCES orders(id),
    FOREIGN KEY(product_id) REFERENCES products(id)
);

DELETE FROM order_items;
DELETE FROM orders;
DELETE FROM products;
DELETE FROM customers;
DELETE FROM categories;

INSERT INTO categories (id, name) VALUES (1,'Electronics'), (2,'Books');
INSERT INTO products (id, name, price, category_id) VALUES
    (1,'Laptop',3200,1), (2,'Phone',1800,1), (3,'Novel',60,2);
INSERT INTO customers (id, name, city) VALUES (1,'أحمد','Riyadh'), (2,'سارة','Jeddah');
INSERT INTO orders (id, customer_id, order_date) VALUES (1,1,'2026-06-01'), (2,2,'2026-06-05');
INSERT INTO order_items (id, order_id, product_id, qty) VALUES
    (1,1,1,1), (2,1,3,2), (3,2,2,1);
"""
)
conn.commit()
conn.close()
print("تم إنشاء sample.db بنجاح.")
