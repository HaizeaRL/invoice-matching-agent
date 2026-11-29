

CREATE TABLE subsidiary(
	id INTEGER PRIMARY KEY,
	nif TEXT NOT NULL UNIQUE,
	name TEXT NOT NULL
	);
	
CREATE TABLE product(
	sku TEXT NOT NULL PRIMARY KEY,
	description TEXT NOT NULL,
	ref_price TEXT NOT NULL
);
 
CREATE TABLE purchase_order(
	id INTEGER PRIMARY KEY,
	po_number TEXT NOT NULL UNIQUE,
	subsidiary_id INTEGER NOT NULL REFERENCES subsidiary(id),
	provider TEXT NOT NULL,
	order_date TEXT NOT NULL
);

CREATE TABLE order_line(
	order_id INTEGER NOT NULL REFERENCES purchase_order(id),
	line_no INTEGER NOT NULL,
	product_id TEXT NOT NULL REFERENCES product(sku),
	description TEXT NOT NULL,
	quantity INTEGER NOT NULL,
	unit_price TEXT NOT NULL,
	PRIMARY KEY (order_id, line_no),
	UNIQUE (order_id, product_id) 
);

CREATE TABLE invoice(
	id INTEGER PRIMARY KEY,
	file_path TEXT NOT NULL UNIQUE,
    file_hash TEXT NOT NULL,
	reception_date TEXT NOT NULL
	);

CREATE TABLE invoice_decision(
    invoice_id INTEGER PRIMARY KEY REFERENCES invoice(id),
    subsidiary_id INTEGER REFERENCES subsidiary(id),
    status TEXT NOT NULL CHECK (status IN ('matched', 'no_match', 'error')),
    reason TEXT
);

CREATE TABLE invoice_match(
    invoice_id INTEGER NOT NULL REFERENCES invoice_decision(invoice_id),
    order_id INTEGER NOT NULL,
    line_no INTEGER NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price TEXT NOT NULL,
    PRIMARY KEY (invoice_id, order_id, line_no),
    FOREIGN KEY (order_id, line_no) REFERENCES order_line(order_id, line_no)
);