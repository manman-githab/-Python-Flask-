# ================= 导入必要的模块 =================
# Flask相关模块：用于创建Web应用
from flask import Flask, render_template, request, redirect, session, url_for, abort, send_from_directory
# functools.wraps：用于装饰器，保持原函数的元数据
from functools import wraps
# 系统相关模块
import sqlite3  # SQLite数据库操作
import os       # 操作系统接口，用于文件路径操作
from datetime import datetime # 日期时间处理
# 文件上传安全处理
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
# 时间戳生成
import time

# ================= 应用配置 =================
# 获取当前文件所在目录的绝对路径（项目根目录）
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# 数据库文件路径：项目根目录/database/library.db
DB_PATH = os.path.join(BASE_DIR, "database", "library.db")
# 上传文件存储路径：项目根目录/static/uploads
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
# 允许上传的图片文件扩展名
ALLOWED_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp"}

# 创建必要的目录（如果不存在）
# exist_ok=True 表示如果目录已存在则不报错
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(os.path.join(BASE_DIR, "database"), exist_ok=True)

# 创建Flask应用实例
# __name__ 是当前模块名，Flask用它来定位资源文件
app = Flask(__name__)
# 设置会话密钥，用于加密session数据
app.secret_key = "library_secret_key"
# 配置上传文件夹路径
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
# 设置最大上传文件大小为10MB（10 * 1024 * 1024 字节）
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024

# ================= 辅助函数 =================

# 登录保护装饰器
# 这是一个装饰器函数，用于保护需要登录才能访问的页面
def login_required(f):
    """
    登录保护装饰器
    如果用户未登录（session中没有user_id），则重定向到登录页面
    """
    @wraps(f)  # 保持原函数的元数据（如函数名、文档字符串等）
    def decorated_function(*args, **kwargs):
        # 检查session中是否存在user_id
        if "user_id" not in session:
            # 如果未登录，重定向到首页（登录页面）
            return redirect(url_for("index"))
        # 如果已登录，执行原函数
        return f(*args, **kwargs)
    return decorated_function

# 数据库连接函数
def get_conn():
    """
    获取数据库连接
    返回一个配置好的SQLite数据库连接对象
    """
    # 连接到SQLite数据库文件
    conn = sqlite3.connect(DB_PATH)
    # 设置行工厂为Row对象，这样可以通过列名访问数据
    # 例如：row["title"] 而不是 row[0]
    conn.row_factory = sqlite3.Row
    # 启用外键约束，确保数据完整性
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def calculate_overdue_days(borrow_date, due_date, return_date=None):
    """
    计算逾期天数
    
    参数:
        borrow_date (str): 借阅日期，格式为 "%Y-%m-%d"
        due_date (str): 应还日期，格式为 "%Y-%m-%d"
        return_date (str, optional): 实际归还日期，格式为 "%Y-%m-%d"
            如果未归还，则使用当前日期
    
    返回:
        int: 逾期天数，如果未逾期则返回 0
    """
    if return_date:
        actual_return = datetime.strptime(return_date, "%Y-%m-%d").date()
    else:
        actual_return = datetime.now().date()
    
    due = datetime.strptime(due_date, "%Y-%m-%d").date()
    
    if actual_return <= due:
        return 0
    
    return (actual_return - due).days

def calculate_fine(overdue_days, fine_per_day=0.1):
    """
    计算罚金
    
    参数:
        overdue_days (int): 逾期天数
        fine_per_day (float, optional): 每天的罚款金额，默认为 0.1
    
    返回:
        float: 计算出的罚金金额
    """
    return overdue_days * fine_per_day

def calculate_compensation_amount(book_price, compensation_type):
    """
    计算赔偿金额
    
    参数:
        book_price (float): 图书价格
        compensation_type (str): 赔偿类型，可选值为 "damage"（损坏）或 "lost"（丢失）
    
    返回:
        float: 计算出的赔偿金额
    """
    if compensation_type == "damage":
        return book_price * 0.5
    elif compensation_type == "lost":
        return book_price * 2 + 10
    else:
        return 0
# ================= 数据库初始化 =================
def init_db():
    """
    初始化数据库，创建所有必要的表
    如果表已存在，则不会重复创建
    """
    with get_conn() as conn:
        # 创建用户表
        # 存储系统用户信息（管理员和普通用户）
        conn.execute('''CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 主键，自动递增
            username TEXT UNIQUE,                  -- 用户名，必须唯一
            password TEXT,                         -- 密码
            role TEXT DEFAULT "user"               -- 角色：user（普通用户）或 admin（管理员）
        )''')
        
        # 创建图书表
        # 存储图书馆的图书信息
        conn.execute('''CREATE TABLE IF NOT EXISTS books(
            id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 主键，自动递增
            title TEXT,                            -- 书名
            author TEXT,                           -- 作者
            isbn TEXT,                             -- ISBN号
            stock INTEGER DEFAULT 0,               -- 库存数量
            cover_url TEXT NOT NULL                -- 封面图片URL
        )''')
        
        # 创建读者表
        # 存储借书读者信息
        conn.execute('''CREATE TABLE IF NOT EXISTS readers(
            id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 主键，自动递增
            name TEXT NOT NULL,                    -- 读者姓名
            stu_id TEXT UNIQUE NOT NULL,           -- 学号，必须唯一
            major TEXT NOT NULL,                   -- 专业
            grade INTEGER NOT NULL,                -- 年级
            is_blacklisted INTEGER DEFAULT 0       -- 是否黑名单（0=否，1=是）
        )''')
        
        # 创建借阅记录表
        # 记录图书借阅和归还信息
        conn.execute('''CREATE TABLE IF NOT EXISTS borrow_records(
            id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 主键，自动递增
            book_id INTEGER NOT NULL,              -- 图书ID，外键
            reader_id INTEGER NOT NULL,            -- 读者ID，外键
            borrow_date TEXT NOT NULL,             -- 借阅日期
            due_date TEXT NOT NULL,                -- 应还日期
            return_date TEXT,                      -- 归还日期（未归还时为NULL）
            returned INTEGER DEFAULT 0,            -- 是否已归还（0=未归还，1=已归还）
            overdue_days INTEGER DEFAULT 0,        -- 逾期天数
            fine_amount REAL DEFAULT 0,            -- 罚款金额
            fine_paid INTEGER DEFAULT 0,           -- 罚款是否已支付（0=未支付，1=已支付）
            FOREIGN KEY(book_id) REFERENCES books(id) ON DELETE CASCADE,      -- 外键约束
            FOREIGN KEY(reader_id) REFERENCES readers(id) ON DELETE CASCADE   -- 外键约束
        )''')
        
        # 创建书评表
        # 存储用户对图书的评价
        conn.execute('''CREATE TABLE IF NOT EXISTS reviews(
            id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 主键，自动递增
            book_id INTEGER NOT NULL,              -- 图书ID，外键
            user_id INTEGER NOT NULL,              -- 用户ID，外键
            rating INTEGER NOT NULL CHECK(rating >= 1 AND rating <= 5),  -- 评分（1-5分）
            title TEXT NOT NULL,                   -- 书评标题
            content TEXT NOT NULL,                 -- 书评内容
            create_time TEXT NOT NULL,             -- 创建时间
            FOREIGN KEY(book_id) REFERENCES books(id) ON DELETE CASCADE,      -- 外键约束
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE       -- 外键约束
        )''')
        
        # 创建通知公告表
        # 存储系统通知和公告信息
        conn.execute('''CREATE TABLE IF NOT EXISTS announcements(
            id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 主键，自动递增
            title TEXT NOT NULL,                   -- 公告标题
            content TEXT NOT NULL,                 -- 公告内容
            create_time TEXT NOT NULL,             -- 创建时间
            author_id INTEGER NOT NULL,            -- 作者ID，外键
            FOREIGN KEY(author_id) REFERENCES users(id) ON DELETE CASCADE     -- 外键约束
        )''')
        conn.execute('''CREATE TABLE IF NOT EXISTS compensation_records(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        book_id INTEGER NOT NULL,
        reader_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL,
        compensation_type TEXT NOT NULL,
        amount REAL NOT NULL,
        description TEXT,
        borrow_record_id INTEGER,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(book_id) REFERENCES books(id) ON DELETE CASCADE,
        FOREIGN KEY(reader_id) REFERENCES readers(id) ON DELETE CASCADE,
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
        FOREIGN KEY(borrow_record_id) REFERENCES borrow_records(id) ON DELETE CASCADE
    )''')

# ================= 文件上传辅助函数 =================

def allowed_file(filename):
    """
    检查文件扩展名是否在允许的范围内
    参数：filename - 文件名
    返回：True 如果文件扩展名被允许，False 否则
    """
    # 分离文件名和扩展名，并将扩展名转换为小写
    _, ext = os.path.splitext(filename.lower())
    # 检查扩展名是否在允许的列表中
    return ext in ALLOWED_EXT

def save_upload_file(file_storage):
    """
    安全地保存上传的文件
    参数：file_storage - Flask文件上传对象
    返回：文件访问URL 或 None（如果保存失败）
    """
    # 使用secure_filename确保文件名安全（移除危险字符）
    filename = secure_filename(file_storage.filename)
    
    # 检查文件名是否为空
    if filename == "":
        return None
    
    # 检查文件类型是否被允许
    if not allowed_file(filename):
        return None
    
    # 生成唯一文件名，防止同名文件冲突
    # 使用当前时间戳（毫秒）作为前缀
    ts = int(time.time() * 1000)
    final_name = f"{ts}_{filename}"
    
    # 构建完整的保存路径
    save_path = os.path.join(app.config["UPLOAD_FOLDER"], final_name)
    
    # 保存文件到磁盘
    file_storage.save(save_path)
    
    # 返回可用于HTML中<img src="">的相对路径
    return f"/static/uploads/{final_name}"

# ================= 认证相关路由 =================

# 首页路由 - 显示登录页面
@app.route("/")
def index():
    """
    首页路由
    访问根路径时显示登录页面
    """
    return render_template("login.html")

# 用户登录处理
@app.route("/login", methods=["POST"])
def login():
    """
    处理用户登录请求
    只接受POST方法，验证用户名和密码
    """
    # 从表单中获取用户名和密码
    u, p = request.form["username"], request.form["password"]
    
    # 连接数据库查询用户信息
    with get_conn() as conn:
        # 使用参数化查询防止SQL注入，先查询用户是否存在
        user = conn.execute("SELECT * FROM users WHERE username=?", (u,)).fetchone()
    
    # 如果找到用户且密码正确
    if user and check_password_hash(user["password"], p):
        # 在session中保存用户信息
        session["user_id"] = user["id"]  # 用户ID
        session["role"] = user["role"]   # 用户角色（user/admin）
        # 登录成功后重定向到图书管理页面
        return redirect(url_for("books"))
    
    # 登录失败，返回错误信息
    return "登录失败：用户名或密码错误", 403

# 用户登出处理
@app.route("/logout")
def logout():
    """
    处理用户登出请求
    清除session中的所有数据，然后重定向到登录页面
    """
    session.clear()  # 清除所有session数据
    return redirect(url_for("index"))  # 重定向到登录页面

# 用户注册处理
@app.route("/register", methods=["GET", "POST"])
def register():
    """
    处理用户注册请求
    GET方法：显示注册页面
    POST方法：处理注册表单提交
    """
    if request.method == "POST":
        # 从表单中获取用户名和密码
        u, p = request.form["username"], request.form["password"]
        
        # 连接数据库插入新用户
        with get_conn() as conn:
            try:
                # 对密码进行哈希处理
                hashed_password = generate_password_hash(p)
                # 插入新用户到数据库
                conn.execute("INSERT INTO users(username,password) VALUES(?,?)", (u, hashed_password))
                conn.commit()  # 提交事务
            except sqlite3.IntegrityError:
                # 如果用户名已存在，返回错误信息
                return "用户名已存在", 400
        
        # 注册成功后重定向到登录页面
        return redirect(url_for("index"))
    
    # GET请求时显示注册页面
    return render_template("register.html")

# ================= 图书管理路由 =================

# 图书列表页面
@app.route("/books")
@login_required  # 需要登录才能访问
def books():
    """
    显示图书列表页面
    支持按书名、作者、ISBN搜索
    """
    # 获取搜索关键词（从URL参数中）
    q = request.args.get("q", "").strip()
    
    with get_conn() as conn:
        if q:
            # 如果有搜索关键词，执行模糊搜索
            books = conn.execute("""SELECT * FROM books WHERE title LIKE ? OR author LIKE ? OR isbn LIKE ? ORDER BY id DESC""",
                                 (f"%{q}%", f"%{q}%", f"%{q}%")).fetchall()
        else:
            # 没有搜索关键词，显示所有图书
            books = conn.execute("SELECT * FROM books ORDER BY id DESC").fetchall()
        
        # 获取所有读者信息（用于借书时选择读者）
        readers = conn.execute("SELECT id, name, stu_id FROM readers ORDER BY name").fetchall()
    
    # 渲染图书列表页面，传递数据
    return render_template("books.html", books=books, readers=readers, q=q)

# 添加新图书
@app.route("/add_book", methods=["POST"])
@login_required  # 需要登录才能访问
def add_book():
    """
    处理添加新图书的请求
    只接受POST方法，需要上传封面图片
    """
    # 从表单中获取图书信息
    t = request.form.get("title", "").strip()      # 书名
    a = request.form.get("author", "").strip()     # 作者
    i = request.form.get("isbn", "").strip()       # ISBN号
    
    # 处理库存数量，如果转换失败则默认为0
    try:
        s = int(request.form.get("stock", "0"))
    except ValueError:
        s = 0

    # 获取上传的封面文件
    cover_file = request.files.get("cover_file")
    if not cover_file or cover_file.filename == "":
        return "必须上传封面文件", 400

    # 保存封面文件并获取访问URL
    cover_url = save_upload_file(cover_file)
    if not cover_url:
        return "不支持的图片格式（允许 png/jpg/jpeg/gif/webp）或文件名非法", 400

    # 将新图书信息保存到数据库
    with get_conn() as conn:
        conn.execute("INSERT INTO books(title,author,isbn,stock,cover_url) VALUES(?,?,?,?,?)", 
                     (t, a, i, s, cover_url))
        conn.commit()  # 提交事务
    
    # 添加成功后重定向到图书列表页面
    return redirect(url_for("books"))

# 删除图书
@app.route("/delete_book/<int:book_id>", methods=["POST"])
@login_required  # 需要登录才能访问
def delete_book(book_id):
    """
    删除指定ID的图书
    同时删除磁盘上的封面图片文件
    """
    with get_conn() as conn:
        # 先获取图书的封面URL，用于删除磁盘文件
        row = conn.execute("SELECT cover_url FROM books WHERE id=?", (book_id,)).fetchone()
        if row:
            url = row["cover_url"]
            # 如果封面URL存在且是上传的文件，则删除磁盘文件
            if url and url.startswith("/static/uploads/"):
                try:
                    # 构建完整的文件路径
                    p = os.path.join(BASE_DIR, url.lstrip("/").replace("/", os.sep))
                    if os.path.exists(p):
                        os.remove(p)  # 删除文件
                except Exception:
                    # 忽略删除文件时的错误（文件可能已被删除）
                    pass
        
        # 从数据库中删除图书记录
        # 由于外键约束，相关的借阅记录和书评也会被自动删除
        conn.execute("DELETE FROM books WHERE id=?", (book_id,))
        conn.commit()  # 提交事务
    
    # 删除成功后重定向到图书列表页面
    return redirect(url_for("books"))

# 编辑图书
@app.route("/edit_book/<int:book_id>", methods=["GET", "POST"])
@login_required  # 需要登录才能访问
def edit_book(book_id):
    """
    编辑指定ID的图书
    GET方法：显示编辑表单
    POST方法：处理编辑表单提交
    """
    with get_conn() as conn:
        if request.method == "POST":
            # 处理编辑表单提交
            title   = request.form.get("title", "").strip()      # 书名
            author  = request.form.get("author", "").strip()     # 作者
            isbn    = request.form.get("isbn", "").strip()       # ISBN号
            
            # 处理库存数量
            try:
                stock = int(request.form.get("stock", "0"))
            except ValueError:
                stock = 0
            
            # 检查是否有新的封面文件上传
            cover_file = request.files.get("cover_file")

            if cover_file and cover_file.filename:
                # 如果有新封面文件，保存并更新封面URL
                cover_url = save_upload_file(cover_file)
                if not cover_url:
                    return "不支持的图片格式", 400
                # 更新所有字段包括封面
                conn.execute("UPDATE books SET title=?, author=?, isbn=?, stock=?, cover_url=? WHERE id=?",
                             (title, author, isbn, stock, cover_url, book_id))
            else:
                # 没有新封面文件，只更新其他字段
                conn.execute("UPDATE books SET title=?, author=?, isbn=?, stock=? WHERE id=?",
                             (title, author, isbn, stock, book_id))
            
            conn.commit()  # 提交事务
            return redirect(url_for("books"))  # 重定向到图书列表

        # GET请求：获取图书信息并显示编辑表单
        book = conn.execute("SELECT id, title, author, isbn, stock, cover_url FROM books WHERE id=?", (book_id,)).fetchone()
    
    # 检查图书是否存在
    if not book:
        return "图书不存在", 404
    
    # 渲染编辑页面，传递图书数据
    return render_template("edit_book.html", book=book)

# ---------- 图书信息（封面墙） ----------
@app.route("/books_info")
@login_required
def books_info():
    # 获取查询参数
    q = request.args.get("q", "").strip()
    sort_by = request.args.get("sort", "random")  # random, title, author, isbn
    page = int(request.args.get("page", 1))
    per_page = 12  # 每页显示12本书
    
    with get_conn() as conn:
        # 构建查询条件
        where_clause = ""
        params = []
        
        if q:
            where_clause = "WHERE title LIKE ? OR author LIKE ? OR isbn LIKE ?"
            params = [f"%{q}%", f"%{q}%", f"%{q}%"]
        
        # 构建排序条件
        order_clause = "ORDER BY RANDOM()"
        if sort_by == "title":
            order_clause = "ORDER BY title ASC"
        elif sort_by == "author":
            order_clause = "ORDER BY author ASC"
        elif sort_by == "isbn":
            order_clause = "ORDER BY isbn ASC"
        
        # 获取总数
        count_sql = f"SELECT COUNT(*) as total FROM books {where_clause}"
        total_books = conn.execute(count_sql, params).fetchone()["total"]
        
        # 计算分页
        total_pages = (total_books + per_page - 1) // per_page
        offset = (page - 1) * per_page
        
        # 获取图书数据
        books_sql = f"""
            SELECT id, title, author, isbn, cover_url, stock
            FROM books 
            {where_clause}
            {order_clause}
            LIMIT ? OFFSET ?
        """
        books = conn.execute(books_sql, params + [per_page, offset]).fetchall()
        
        # 获取借阅统计
        borrow_stats = {}
        if books:
            book_ids = [str(book[0]) for book in books]
            placeholders = ",".join("?" * len(book_ids))
            stats_sql = f"""
                SELECT book_id, COUNT(*) as borrow_count
                FROM borrow_records
                WHERE book_id IN ({placeholders})
                GROUP BY book_id
            """
            stats = conn.execute(stats_sql, book_ids).fetchall()
            borrow_stats = {stat[0]: stat[1] for stat in stats}
        
        # 获取书评统计
        review_stats = {}
        if books:
            review_sql = f"""
                SELECT book_id, AVG(rating) as avg_rating, COUNT(*) as review_count
                FROM reviews
                WHERE book_id IN ({placeholders})
                GROUP BY book_id
            """
            reviews = conn.execute(review_sql, book_ids).fetchall()
            review_stats = {review[0]: {"avg_rating": round(review[1], 1), "count": review[2]} for review in reviews}
    
    return render_template("books_info.html", 
                         books=books,
                         borrow_stats=borrow_stats,
                         review_stats=review_stats,
                         q=q,
                         sort_by=sort_by,
                         page=page,
                         total_pages=total_pages,
                         total_books=total_books)

# ---------- 读者 ----------
@app.route("/readers")
@login_required
def readers():
    q = request.args.get("q", "").strip()
    with get_conn() as conn:
        if q:
            readers = conn.execute("""SELECT * FROM readers WHERE name LIKE ? OR stu_id LIKE ? OR major LIKE ? ORDER BY id DESC""",
                                   (f"%{q}%", f"%{q}%", f"%{q}%")).fetchall()
        else:
            readers = conn.execute("SELECT * FROM readers ORDER BY id DESC").fetchall()
    return render_template("readers.html", readers=readers, q=q)

@app.route("/add_reader", methods=["POST"])
@login_required
def add_reader():
    name, stu_id, major = request.form.get("name", "").strip(), request.form.get("stu_id", "").strip(), request.form.get("major", "").strip()
    try:
        grade = int(request.form.get("grade", "1"))
    except ValueError:
        grade = 1
    with get_conn() as conn:
        try:
            conn.execute("INSERT INTO readers(name,stu_id,major,grade) VALUES(?,?,?,?)",
                         (name, stu_id, major, grade))
            conn.commit()
        except sqlite3.IntegrityError:
            return "学号已存在", 400
    return redirect(url_for("readers"))

@app.route("/edit_reader/<int:reader_id>", methods=["GET", "POST"])
@login_required
def edit_reader(reader_id):
    with get_conn() as conn:
        if request.method == "POST":
            name, stu_id, major = request.form.get("name", "").strip(), request.form.get("stu_id", "").strip(), request.form.get("major", "").strip()
            try:
                grade = int(request.form.get("grade", "1"))
            except ValueError:
                grade = 1
            conn.execute("UPDATE readers SET name=?, stu_id=?, major=?, grade=? WHERE id=?",
                         (name, stu_id, major, grade, reader_id))
            conn.commit()
            return redirect(url_for("readers"))
        reader = conn.execute("SELECT * FROM readers WHERE id=?", (reader_id,)).fetchone()
    if not reader:
        return "读者不存在", 404
    return render_template("edit_reader.html", reader=reader)

@app.route("/delete_reader/<int:reader_id>", methods=["POST"])
@login_required
def delete_reader(reader_id):
    with get_conn() as conn:
        conn.execute("DELETE FROM readers WHERE id=?", (reader_id,))
        conn.commit()
    return redirect(url_for("readers"))

# ================= 借阅图书 =================
@app.route("/borrow_book", methods=["POST"])
@login_required
def borrow_book():
    """
    处理借阅图书请求：
    1. 参数校验
    2. 库存检查
    3. 写入借阅记录（含应还日期）
    4. 扣减库存
    5. 立即更新逾期状态
    """
    from datetime import datetime, timedelta

    try:
        book_id   = int(request.form["book_id"])
        reader_id = int(request.form["reader_id"])
    except Exception:
        return "参数错误", 400

    borrow_date = datetime.now().strftime("%Y-%m-%d")
    due_date    = (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d")

    with get_conn() as conn:
        # 1. 库存检查
        stock_row = conn.execute(
            "SELECT stock FROM books WHERE id = ?", (book_id,)
        ).fetchone()
        if not stock_row or stock_row["stock"] <= 0:
            return "库存不足", 400

        # 2. 插入借阅记录
        conn.execute("""
            INSERT INTO borrow_records
            (book_id, reader_id, borrow_date, due_date, returned, overdue_days, fine_amount, fine_paid)
            VALUES (?, ?, ?, ?, 0, 0, 0.0, 0)
        """, (book_id, reader_id, borrow_date, due_date))

        # 3. 扣减库存
        conn.execute(
            "UPDATE books SET stock = stock - 1 WHERE id = ?", (book_id,)
        )

        # 4. 立即刷新逾期状态（方便立刻看到违规数据）
        check_and_update_overdue_status()

        conn.commit()

    return redirect(url_for("books"))

# 借阅记录列表
@app.route("/borrow")
@login_required  # 需要登录才能访问
def borrow():
    """
    显示借阅记录列表
    支持按书名、读者姓名、学号搜索
    """
    # 获取搜索关键词
    q = request.args.get("q", "").strip()
    
    with get_conn() as conn:
        # 基础SQL查询：连接借阅记录、图书、读者三个表
        base_sql = '''
            SELECT br.id, b.title, r.name, r.stu_id, br.borrow_date, br.returned
            FROM borrow_records br
            JOIN books b ON br.book_id = b.id
            JOIN readers r ON br.reader_id = r.id
            '''
        
        if q:
            # 如果有搜索关键词，添加WHERE条件
            sql = base_sql + ''' WHERE (b.title LIKE ? OR r.name LIKE ? OR r.stu_id LIKE ?)
                                 ORDER BY br.id DESC'''
            records = conn.execute(sql, (f"%{q}%", f"%{q}%", f"%{q}%")).fetchall()
        else:
            # 没有搜索关键词，显示所有记录
            sql = base_sql + " ORDER BY br.id DESC"
            records = conn.execute(sql).fetchall()
    
    # 渲染借阅记录页面
    return render_template("borrow.html", records=records, q=q)

# 归还图书
@app.route("/return_book/<int:record_id>")
@login_required  # 需要登录才能访问
def return_book(record_id):
    """
    处理图书归还
    更新借阅记录状态，增加图书库存
    """
    with get_conn() as conn:
        # 获取借阅记录对应的图书ID
        row = conn.execute("SELECT book_id FROM borrow_records WHERE id=?", (record_id,)).fetchone()
        if row:
            book_id = row["book_id"]
            
            # 更新借阅记录：标记为已归还，设置归还日期
            conn.execute("UPDATE borrow_records SET returned=1, return_date=? WHERE id=?",
                         (datetime.now().strftime("%Y-%m-%d"), record_id))
            
            # 增加图书库存
            conn.execute("UPDATE books SET stock=stock+1 WHERE id=?", (book_id,))
            
            conn.commit()  # 提交事务
    
    # 归还成功后重定向到借阅记录页面
    return redirect(url_for("borrow"))

# ================= 统计功能路由 =================

# 数据统计页面
@app.route("/stats")
@login_required  # 需要登录才能访问
def stats():
    """
    显示图书馆运营数据统计页面
    包括基础统计、借阅统计、热门图书、活跃读者等信息
    """
    with get_conn() as conn:
        # ========== 基础统计 ==========
        # 图书总数
        total_books = conn.execute("SELECT COUNT(*) as c FROM books").fetchone()["c"]
        # 读者总数
        total_readers = conn.execute("SELECT COUNT(*) as c FROM readers").fetchone()["c"]
        # 书评总数
        total_reviews = conn.execute("SELECT COUNT(*) as c FROM reviews").fetchone()["c"]
        
        # ========== 借阅统计 ==========
        # 当前未归还的借阅数量
        current_borrows = conn.execute("SELECT COUNT(*) as c FROM borrow_records WHERE returned=0").fetchone()["c"]
        # 总借阅次数
        total_borrows = conn.execute("SELECT COUNT(*) as c FROM borrow_records").fetchone()["c"]
        # 已归还数量
        returned_borrows = total_borrows - current_borrows
        
        # ========== 库存统计 ==========
        # 总库存数量
        total_stock = conn.execute("SELECT SUM(stock) as s FROM books").fetchone()["s"] or 0
        # 可借库存数量（库存大于0的图书）
        available_stock = conn.execute("SELECT SUM(stock) as s FROM books WHERE stock > 0").fetchone()["s"] or 0
        
        # 热门图书（借阅次数最多）
        popular_books = conn.execute('''
            SELECT b.title, b.author, COUNT(br.id) as borrow_count
            FROM books b
            LEFT JOIN borrow_records br ON b.id = br.book_id
            GROUP BY b.id, b.title, b.author
            ORDER BY borrow_count DESC
            LIMIT 5
        ''').fetchall()
        
        # 活跃读者（借阅次数最多）
        active_readers = conn.execute('''
            SELECT r.name, r.stu_id, COUNT(br.id) as borrow_count
            FROM readers r
            LEFT JOIN borrow_records br ON r.id = br.reader_id
            GROUP BY r.id, r.name, r.stu_id
            ORDER BY borrow_count DESC
            LIMIT 5
        ''').fetchall()
        
        # 最近借阅记录
        recent_borrows = conn.execute('''
            SELECT b.title, r.name, br.borrow_date, br.returned
            FROM borrow_records br
            JOIN books b ON br.book_id = b.id
            JOIN readers r ON br.reader_id = r.id
            ORDER BY br.id DESC
            LIMIT 10
        ''').fetchall()
        
        # 书评统计
        avg_rating = conn.execute("SELECT AVG(rating) as avg FROM reviews").fetchone()["avg"]
        avg_rating = round(avg_rating, 1) if avg_rating else 0
        
        # 评分分布
        rating_distribution = conn.execute('''
            SELECT rating, COUNT(*) as count
            FROM reviews
            GROUP BY rating
            ORDER BY rating
        ''').fetchall()
        
        # 最近书评
        recent_reviews = conn.execute('''
            SELECT r.title, r.rating, r.create_time, b.title as book_title, u.username
            FROM reviews r
            JOIN books b ON r.book_id = b.id
            JOIN users u ON r.user_id = u.id
            ORDER BY r.id DESC
            LIMIT 5
        ''').fetchall()
        
        # 月度借阅趋势（最近6个月）
        monthly_borrows = conn.execute('''
            SELECT strftime('%Y-%m', borrow_date) as month, COUNT(*) as count
            FROM borrow_records
            WHERE borrow_date >= date('now', '-6 months')
            GROUP BY strftime('%Y-%m', borrow_date)
            ORDER BY month
        ''').fetchall()
        
        # 专业分布
        major_distribution = conn.execute('''
            SELECT major, COUNT(*) as count
            FROM readers
            GROUP BY major
            ORDER BY count DESC
        ''').fetchall()
        
        # 年级分布
        grade_distribution = conn.execute('''
            SELECT grade, COUNT(*) as count
            FROM readers
            GROUP BY grade
            ORDER BY grade
        ''').fetchall()
        
        # 将Row对象转换为字典列表，以便JSON序列化
        monthly_borrows = [dict(row) for row in monthly_borrows]
        major_distribution = [dict(row) for row in major_distribution]
        grade_distribution = [dict(row) for row in grade_distribution]
        popular_books = [dict(row) for row in popular_books]
        active_readers = [dict(row) for row in active_readers]
        recent_borrows = [dict(row) for row in recent_borrows]
        rating_distribution = [dict(row) for row in rating_distribution]
        recent_reviews = [dict(row) for row in recent_reviews]
        
    return render_template("stats.html", 
                         total_books=total_books,
                         total_readers=total_readers,
                         total_reviews=total_reviews,
                         current_borrows=current_borrows,
                         total_borrows=total_borrows,
                         returned_borrows=returned_borrows,
                         total_stock=total_stock,
                         available_stock=available_stock,
                         popular_books=popular_books,
                         active_readers=active_readers,
                         recent_borrows=recent_borrows,
                         avg_rating=avg_rating,
                         rating_distribution=rating_distribution,
                         recent_reviews=recent_reviews,
                         monthly_borrows=monthly_borrows,
                         major_distribution=major_distribution,
                         grade_distribution=grade_distribution)
# ================= 书评模块 =================

# 书评列表页面
@app.route("/reviews")
@login_required  # 需要登录才能访问
def reviews():
    """
    显示书评列表页面
    支持按书名、作者、书评标题、内容搜索
    """
    # 获取搜索关键词
    q = request.args.get("q", "").strip()
    
    with get_conn() as conn:
        if q:
            # 如果有搜索关键词，执行模糊搜索
            reviews = conn.execute('''
                SELECT r.id, r.book_id, r.title, r.rating, r.content, r.create_time, 
                       b.title as book_title, b.author as book_author, u.username
                FROM reviews r
                JOIN books b ON r.book_id = b.id
                JOIN users u ON r.user_id = u.id
                WHERE b.title LIKE ? OR b.author LIKE ? OR r.title LIKE ? OR r.content LIKE ?
                ORDER BY r.id DESC
            ''', (f"%{q}%", f"%{q}%", f"%{q}%", f"%{q}%")).fetchall()
        else:
            # 没有搜索关键词，显示所有书评
            reviews = conn.execute('''
                SELECT r.id, r.book_id, r.title, r.rating, r.content, r.create_time, 
                       b.title as book_title, b.author as book_author, u.username
                FROM reviews r
                JOIN books b ON r.book_id = b.id
                JOIN users u ON r.user_id = u.id
                ORDER BY r.id DESC
            ''').fetchall()
    
    # 渲染书评列表页面
    return render_template("reviews.html", reviews=reviews, q=q)

# 添加书评
@app.route("/review/add", methods=["GET", "POST"])
@login_required  # 需要登录才能访问
def add_review():
    """
    添加新书评
    GET方法：显示添加书评表单
    POST方法：处理书评提交
    """
    if request.method == "POST":
        # 处理书评表单提交
        book_id = request.form.get("book_id", "").strip()      # 图书ID
        rating = request.form.get("rating", "").strip()        # 评分
        title = request.form.get("title", "").strip()          # 书评标题
        content = request.form.get("content", "").strip()      # 书评内容
        
        # 验证所有字段都不为空
        if not all([book_id, rating, title, content]):
            return "所有字段都不能为空", 400
        
        try:
            # 转换数据类型并验证
            book_id = int(book_id)
            rating = int(rating)
            if rating < 1 or rating > 5:
                return "评分必须在1-5之间", 400
        except ValueError:
            return "参数格式错误", 400
        
        with get_conn() as conn:
            # 检查图书是否存在
            book = conn.execute("SELECT id FROM books WHERE id=?", (book_id,)).fetchone()
            if not book:
                return "图书不存在", 404
            
            # 检查用户是否已经评价过这本书（防止重复评价）
            existing = conn.execute("SELECT id FROM reviews WHERE book_id=? AND user_id=?", 
                                  (book_id, session["user_id"])).fetchone()
            if existing:
                return "您已经评价过这本书了", 400
            
            # 插入新书评到数据库
            conn.execute('''
                INSERT INTO reviews(book_id, user_id, rating, title, content, create_time)
                VALUES(?, ?, ?, ?, ?, ?)
            ''', (book_id, session["user_id"], rating, title, content, 
                  datetime.now().strftime("%Y-%m-%d %H:%M")))
            conn.commit()  # 提交事务
        
        # 添加成功后重定向到书评列表页面
        return redirect(url_for("reviews"))
    
    # GET请求：显示添加书评页面
    # 获取指定图书ID（如果从图书页面跳转过来）
    book_id = request.args.get("book_id", "").strip()
    
    # 获取所有图书列表供用户选择
    with get_conn() as conn:
        books = conn.execute("SELECT id, title, author FROM books ORDER BY title").fetchall()
    
    # 渲染添加书评页面
    return render_template("review_edit.html", mode="add", books=books, selected_book_id=book_id)

@app.route("/review/edit/<int:review_id>", methods=["GET", "POST"])
@login_required
def edit_review(review_id):
    with get_conn() as conn:
        if request.method == "POST":
            rating = request.form.get("rating", "").strip()
            title = request.form.get("title", "").strip()
            content = request.form.get("content", "").strip()
            
            if not all([rating, title, content]):
                return "所有字段都不能为空", 400
            
            try:
                rating = int(rating)
                if rating < 1 or rating > 5:
                    return "评分必须在1-5之间", 400
            except ValueError:
                return "参数格式错误", 400
            
            # 检查权限：只能编辑自己的书评
            review = conn.execute("SELECT user_id FROM reviews WHERE id=?", (review_id,)).fetchone()
            if not review:
                return "书评不存在", 404
            if review["user_id"] != session["user_id"] and session.get("role") != "admin":
                return "没有权限编辑此书评", 403
            
            conn.execute('''
                UPDATE reviews SET rating=?, title=?, content=? WHERE id=?
            ''', (rating, title, content, review_id))
            conn.commit()
            return redirect(url_for("reviews"))
        
        # GET请求，显示编辑页面
        review = conn.execute('''
            SELECT r.id, r.book_id, r.rating, r.title, r.content, b.title as book_title, b.author as book_author
            FROM reviews r
            JOIN books b ON r.book_id = b.id
            WHERE r.id = ?
        ''', (review_id,)).fetchone()
        
        if not review:
            return "书评不存在", 404
        
        # 检查权限
        if review["user_id"] != session["user_id"] and session.get("role") != "admin":
            return "没有权限编辑此书评", 403
    
    return render_template("review_edit.html", mode="edit", review=review)

@app.route("/review/delete/<int:review_id>", methods=["POST"])
@login_required
def delete_review(review_id):
    with get_conn() as conn:
        # 检查权限：只能删除自己的书评或管理员
        review = conn.execute("SELECT user_id FROM reviews WHERE id=?", (review_id,)).fetchone()
        if not review:
            return "书评不存在", 404
        if review["user_id"] != session["user_id"] and session.get("role") != "admin":
            return "没有权限删除此书评", 403
        
        conn.execute("DELETE FROM reviews WHERE id=?", (review_id,))
        conn.commit()
    return redirect(url_for("reviews"))

@app.route("/book/<int:book_id>/reviews")
@login_required
def book_reviews(book_id):
    with get_conn() as conn:
        book = conn.execute("SELECT id, title, author FROM books WHERE id=?", (book_id,)).fetchone()
        if not book:
            return "图书不存在", 404
        
        reviews = conn.execute('''
            SELECT r.id, r.title, r.rating, r.content, r.create_time, u.username
            FROM reviews r
            JOIN users u ON r.user_id = u.id
            WHERE r.book_id = ?
            ORDER BY r.id DESC
        ''', (book_id,)).fetchall()
        
        # 计算平均评分
        avg_rating = conn.execute("SELECT AVG(rating) as avg FROM reviews WHERE book_id=?", (book_id,)).fetchone()["avg"]
        avg_rating = round(avg_rating, 1) if avg_rating else 0
    
    return render_template("book_reviews.html", book=book, reviews=reviews, avg_rating=avg_rating)

# ================= 通知公告模块 =================

# 列表 + 详情
@app.route("/announcements")
@login_required
def announcements():
    with get_conn() as conn:
        rows = conn.execute('''
            SELECT a.id, a.title, a.create_time, u.username
            FROM announcements a
            JOIN users u ON a.author_id = u.id
            ORDER BY a.id DESC
        ''').fetchall()
    return render_template("announcements.html", records=rows)

# 新增
@app.route("/announcement/add", methods=["GET", "POST"])
@login_required
def add_announcement():
    if session.get("role") != "admin":
        abort(403)
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        content = request.form.get("content", "").strip()
        if not title or not content:
            return "标题和内容不能为空", 400
        with get_conn() as conn:
            conn.execute("INSERT INTO announcements(title,content,create_time,author_id) VALUES(?,?,?,?)",
                         (title, content, datetime.now().strftime("%Y-%m-%d %H:%M"), session["user_id"]))
            conn.commit()
        return redirect(url_for("announcements"))
    return render_template("announcement_edit.html", mode="add")

# 编辑
@app.route("/announcement/edit/<int:aid>", methods=["GET", "POST"])
@login_required
def edit_announcement(aid):
    if session.get("role") != "admin":
        abort(403)
    with get_conn() as conn:
        if request.method == "POST":
            title = request.form.get("title", "").strip()
            content = request.form.get("content", "").strip()
            conn.execute("UPDATE announcements SET title=?, content=? WHERE id=?",
                         (title, content, aid))
            conn.commit()
            return redirect(url_for("announcements"))
        row = conn.execute("SELECT * FROM announcements WHERE id=?", (aid,)).fetchone()
        if not row:
            abort(404)
    return render_template("announcement_edit.html", mode="edit", rec=row)

# 删除
@app.route("/announcement/delete/<int:aid>", methods=["POST"])
@login_required
def delete_announcement(aid):
    if session.get("role") != "admin":
        abort(403)
    with get_conn() as conn:
        conn.execute("DELETE FROM announcements WHERE id=?", (aid,))
        conn.commit()
    return redirect(url_for("announcements"))


# ================= 综合违规管理路由 =================

@app.route("/violations")
@login_required
def violations():
    """
    综合违规管理页面
    """
    try:
        # 修复数据库结构
        fix_database_schema()
        
        # 检查并更新逾期状态
        check_and_update_overdue_status()
        
        with get_conn() as conn:
            # 获取逾期记录
            overdue_records = conn.execute('''
                SELECT br.id, b.title, b.author, r.name, r.stu_id, 
                       br.borrow_date, br.due_date, br.overdue_days, 
                       br.fine_amount, br.fine_paid
                FROM borrow_records br
                JOIN books b ON br.book_id = b.id
                JOIN readers r ON br.reader_id = r.id
                WHERE br.returned = 0 AND br.overdue_days > 0
                ORDER BY br.overdue_days DESC
            ''').fetchall()
            
            # 获取黑名单用户
            blacklisted_users = conn.execute('''
                SELECT r.id, r.name, r.stu_id, r.major, r.grade, 
                       r.overdue_count, r.is_blacklisted
                FROM readers r
                WHERE r.is_blacklisted = 1
                ORDER BY r.overdue_count DESC
            ''').fetchall()
            
            # 获取赔偿记录
            compensation_records = conn.execute('''
                SELECT cr.id, cr.compensation_type, cr.amount, cr.description, 
                       cr.created_at, b.title, b.author, r.name, r.stu_id, u.username
                FROM compensation_records cr
                JOIN books b ON cr.book_id = b.id
                JOIN readers r ON cr.reader_id = r.id
                JOIN users u ON cr.user_id = u.id
                ORDER BY cr.id DESC
                LIMIT 50
            ''').fetchall()
            
            # 获取统计数据
            stats = conn.execute('''
                SELECT 
                    (SELECT COUNT(*) FROM borrow_records WHERE returned = 0 AND overdue_days > 0) as overdue_count,
                    (SELECT COUNT(*) FROM readers WHERE is_blacklisted = 1) as blacklist_count,
                    (SELECT COUNT(*) FROM compensation_records) as compensation_count,
                    (SELECT IFNULL(SUM(fine_amount), 0) FROM borrow_records WHERE returned = 0 AND fine_paid = 0) as total_unpaid_fines,
                    (SELECT IFNULL(SUM(amount), 0) FROM compensation_records) as total_compensation
            ''').fetchone()
            # 获取下拉数据源（用于新增赔偿模态框）
            books   = conn.execute("SELECT id, title, author FROM books ORDER BY title").fetchall()
            readers = conn.execute("SELECT id, name, stu_id FROM readers ORDER BY name").fetchall()

        return render_template("violations.html",
                             overdue_records=overdue_records,
                             blacklisted_users=blacklisted_users,
                             compensation_records=compensation_records,
                             stats=stats,
                             books=books,
                             readers=readers)
        
        
                             
    except Exception as e:
        # 如果数据库有问题，返回空数据页面
        import traceback
        traceback.print_exc()  # 打印错误信息到控制台
        return render_template("violations.html", 
                             overdue_records=[],
                             blacklisted_users=[],
                             compensation_records=[],
                             stats={'overdue_count': 0, 'blacklist_count': 0, 'compensation_count': 0, 'total_unpaid_fines': 0, 'total_compensation': 0})
    
# 在 app.py 中添加这个函数
# 替换 fix_database_schema 函数
def fix_database_schema():
    """
    修复数据库结构，添加所有缺失的列
    """
    try:
        with get_conn() as conn:
            # 1. 检查 borrow_records 表的现有结构
            cursor = conn.execute("PRAGMA table_info(borrow_records)")
            existing_columns = [row[1] for row in cursor.fetchall()]
            
            # 2. 添加缺失的列（逐个添加，避免事务问题）
            if 'due_date' not in existing_columns:
                try:
                    conn.execute("ALTER TABLE borrow_records ADD COLUMN due_date TEXT")
                except:
                    pass
            
            if 'overdue_days' not in existing_columns:
                try:
                    conn.execute("ALTER TABLE borrow_records ADD COLUMN overdue_days INTEGER DEFAULT 0")
                except:
                    pass
            
            if 'fine_amount' not in existing_columns:
                try:
                    conn.execute("ALTER TABLE borrow_records ADD COLUMN fine_amount REAL DEFAULT 0.0")
                except:
                    pass
            
            if 'fine_paid' not in existing_columns:
                try:
                    conn.execute("ALTER TABLE borrow_records ADD COLUMN fine_paid INTEGER DEFAULT 0")
                except:
                    pass
            
            # 3. 检查 readers 表
            cursor = conn.execute("PRAGMA table_info(readers)")
            existing_columns = [row[1] for row in cursor.fetchall()]
            
            if 'is_blacklisted' not in existing_columns:
                try:
                    conn.execute("ALTER TABLE readers ADD COLUMN is_blacklisted INTEGER DEFAULT 0")
                except:
                    pass
            
            if 'overdue_count' not in existing_columns:
                try:
                    conn.execute("ALTER TABLE readers ADD COLUMN overdue_count INTEGER DEFAULT 0")
                except:
                    pass
            
            # 4. 检查 books 表
            cursor = conn.execute("PRAGMA table_info(books)")
            existing_columns = [row[1] for row in cursor.fetchall()]
            
            if 'price' not in existing_columns:
                try:
                    conn.execute("ALTER TABLE books ADD COLUMN price REAL DEFAULT 20.0")
                except:
                    pass
            
            # 5. 创建赔偿记录表（如果不存在）
            conn.execute('''CREATE TABLE IF NOT EXISTS compensation_records(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                book_id INTEGER NOT NULL,
                reader_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                compensation_type TEXT NOT NULL,
                amount REAL NOT NULL,
                description TEXT,
                borrow_record_id INTEGER,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(book_id) REFERENCES books(id) ON DELETE CASCADE,
                FOREIGN KEY(reader_id) REFERENCES readers(id) ON DELETE CASCADE,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY(borrow_record_id) REFERENCES borrow_records(id) ON DELETE CASCADE
            )''')
            
            conn.commit()
            return True
            
    except Exception as e:
        print("Database fix error:", str(e))
        return False

# 简化 check_and_update_overdue_status 函数
def check_and_update_overdue_status():
    """
    检查并更新所有借阅记录的逾期状态
    """
    try:
        with get_conn() as conn:
            # 首先检查 due_date 列是否存在
            cursor = conn.execute("PRAGMA table_info(borrow_records)")
            existing_columns = [row[1] for row in cursor.fetchall()]
            
            if 'due_date' not in existing_columns:
                return  # 如果列不存在，先跳过处理
                
            # 获取所有未归还的借阅记录
            records = conn.execute("""
                SELECT br.id, br.borrow_date, br.due_date, br.reader_id
                FROM borrow_records br
                WHERE br.returned = 0 AND br.due_date IS NOT NULL
            """).fetchall()
            
            for record in records:
                overdue_days = calculate_overdue_days(
                    record["borrow_date"], 
                    record["due_date"]
                )
                
                if overdue_days > 0:
                    # 计算罚金
                    fine_amount = calculate_fine(overdue_days)
                    
                    # 更新借阅记录
                    conn.execute("""
                        UPDATE borrow_records 
                        SET overdue_days = ?, fine_amount = ?
                        WHERE id = ?
                    """, (overdue_days, fine_amount, record["id"]))
            
            conn.commit()
            # 逾期次数 >= 3 次且还没拉黑 → 拉黑
            conn.execute("""
                UPDATE readers
                SET is_blacklisted = 1
                WHERE id IN (
                    SELECT reader_id
                    FROM borrow_records
                    WHERE returned = 0 AND overdue_days > 0
                    GROUP BY reader_id
                    HAVING COUNT(*) >= 3
                ) AND is_blacklisted = 0
            """)
    except Exception as e:
        # 静默处理错误，避免影响主程序
        pass

# 新增赔偿记录 —— 只接受 POST
@app.route('/compensation/add', methods=['POST'])
@login_required
def add_compensation():
    if session.get("role") != "admin":
        abort(403)

    book_id   = int(request.form.get("book_id"))
    reader_id = int(request.form.get("reader_id"))
    ctype     = request.form.get("compensation_type")   # damage / lost
    amount    = float(request.form.get("amount"))
    desc      = request.form.get("description", "").strip() or None

    with get_conn() as conn:
        conn.execute("""
            INSERT INTO compensation_records
            (book_id, reader_id, user_id, compensation_type, amount, description)
            VALUES (?,?,?,?,?,?)
        """, (book_id, reader_id, session["user_id"], ctype, amount, desc))
        conn.commit()

    return redirect(url_for("violations"))
# ================= 应用启动 =================

   # 在 app.py 的 main 部分
if __name__ == "__main__":
    """
    当直接运行此文件时执行以下代码
    """
    try:
        # 初始化数据库（创建所有必要的表）
        init_db()
        
        # 修复数据库结构（静默模式）
        try:
            fix_database_schema()
        except:
            pass  # 忽略修复错误
        
        print("应用启动成功！")
        
    except Exception as e:
        print("应用启动失败：", str(e))
    
    # 启动Flask开发服务器
    app.run(debug=True, port=5001)
