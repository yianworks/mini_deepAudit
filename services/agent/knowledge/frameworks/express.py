
"""
Express.js 框架安全知识

包含 Express 特有的安全模式和最佳实践
"""
from ..base import KnowledgeDocument, KnowledgeCategory


EXPRESS_SECURITY = KnowledgeDocument(
    id="framework_express",
    title="Express.js Framework Security",
    category=KnowledgeCategory.FRAMEWORK,
    languages=["javascript", "typescript"],
    tags=["express", "nodejs", "javascript", "web"],
    content="""


Express.js 是 Node.js 最流行的 Web 框架，需要注意多项安全配置。

## 常见漏洞模式

### XSS
```javascript
// 危险 - 直接输出用户输入
app.get('/search', (req, res) => {
    const query = req.query.q;
    res.send(`<h1>Results for: ${query}</h1>`);
});

// 安全 - 使用模板引擎自动转义
app.set('view engine', 'ejs');
res.render('search', { query });

// 安全 - 手动转义

const escape = require('escape-html');
res.send(`<h1>Results: ${escape(query)}</h1>`);
```

### SQL 注入
```javascript
// 危险 - 字符串拼接
const userId = req.query.id;
const query = `SELECT * FROM users WHERE id = ${userId}`;
connection.query(query);

// 安全 - 参数化查询
const query = 'SELECT * FROM users WHERE id = ?';
connection.query(query, [userId]);

// 安全 - ORM
User.findByPk(userId);
User.findOne({ where: { id: userId } });
```

### 命令注入
```javascript
// 危险 - shell=True
const { exec } = require('child_process');
const cmd = `ls ${req.query.dir}`;
exec(cmd, (error, stdout, stderr) => {
    res.send(stdout);
});

// 安全 - 参数列表
const { spawn } = require('child_process');
const ls = spawn('ls', ['-la', validatedDir]);
ls.stdout.on('data', (data) => {
    res.send(data.toString());
});
```

### 路径遍历
```javascript
// 危险 - 直接拼接路径
const filePath = path.join(__dirname, req.query.file);
res.sendFile(filePath);

// 安全 - 验证和规范化
const filePath = path.resolve(__dirname, 'files', req.query.file);
if (!filePath.startsWith(path.resolve(__dirname, 'files'))) {
    return res.status(403).send('Access denied');
}
res.sendFile(filePath);

// 更安全 - 使用文件 ID
app.get('/file/:id', async (req, res) => {
    const file = await File.findById(req.params.id);
    if (!file || file.userId !== req.user.id) {
        return res.status(404).send('Not found');
    }
    res.sendFile(file.path);
});
```

### CSRF
```javascript
// 安全 - 使用 csurf 中间件
const csrf = require('csurf');
const csrfProtection = csrf({ cookie: true });

app.post('/form', csrfProtection, (req, res) => {
    res.send('Form processed');
});

// 或使用 express-csurf
const csrf = require('express-csurf');
const csrfProtection = csrf({ cookie: true });
app.use(csrfProtection);
```

## 安全中间件配置

### helmet.js - 安全头
```javascript
const helmet = require('helmet');

// 基础安全头
app.use(helmet());

// 自定义配置
app.use(helmet({
    contentSecurityPolicy: {
        directives: {
            defaultSrc: ["'self'"],
            scriptSrc: ["'self'", "'unsafe-inline'"],
            styleSrc: ["'self'", "'unsafe-inline'"],
            imgSrc: ["'self'", 'data:', 'https:'],
        },
    },
    hsts: {
        maxAge: 31536000,
        includeSubDomains: true,
        preload: true
    },
}));
```

### express-rate-limit - 速率限制
```javascript
const rateLimit = require('express-rate-limit');

const limiter = rateLimit({
    windowMs: 15 * 60 * 1000,  // 15 分钟
    max: 100,                    // 每个IP最多100个请求
    message: 'Too many requests'
});

app.use('/api', limiter);

// 登录接口严格限制
const loginLimiter = rateLimit({
    windowMs: 15 * 60 * 1000,
    max: 5,
    skipSuccessfulRequests: false
});

app.post('/login', loginLimiter, (req, res) => {
    // 登录逻辑
});
```

### body-parser - 请求体大小限制
```javascript
app.use(express.json({ limit: '10mb' }));
app.use(express.urlencoded({ extended: true, limit: '10mb' }));

# 更安全 - 限制更小
app.use(express.json({ limit: '100kb' }));
app.use(express.urlencoded({ extended: true, limit: '100kb' }));
```

## 会话安全

```javascript
const session = require('express-session');
const MongoDBStore = require('connect-mongodb-session')(session);

app.use(session({
    secret: process.env.SESSION_SECRET,
    name: 'sessionId',
    cookie: {
        secure: true,           # 仅 HTTPS
        httpOnly: true,          # 防止 JavaScript 访问
        sameSite: 'lax',         # CSRF 保护
        maxAge: 1000 * 60 * 60 * 24  # 24 小时
    },
    resave: false,
    saveUninitialized: false,
    store: new MongoDBStore({
        uri: process.env.MONGO_URI,
        collection: 'sessions'
    })
}));
```

## 认证最佳实践

```javascript
# 使用 Passport.js
const passport = require('passport');
const LocalStrategy = require('passport-local').Strategy;

passport.use(new LocalStrategy(
    async (username, password, done) => {
        const user = await User.findOne({ username });
        if (!user) {
            return done(null, false, { message: 'Incorrect username.' });
        }
        const isValid = await bcrypt.compare(password, user.password);
        if (!isValid) {
            return done(null, false, { message: 'Incorrect password.' });
        }
        return done(null, user);
    }
));

# 路由保护
function ensureAuthenticated(req, res, next) {
    if (req.isAuthenticated()) {
        return next();
    }
    res.redirect('/login');
}

app.get('/profile', ensureAuthenticated, (req, res) => {
    res.send('Profile page');
});
```

## 安全检查清单

```javascript
// 推荐的安全配置顺序
const express = require('express');
const helmet = require('helmet');
const rateLimit = require('express-rate-limit');
const csrf = require('csurf');

const app = express();

// 1. 安全头
app.use(helmet());

// 2. 速率限制
app.use(rateLimit({
    windowMs: 15 * 60 * 1000,
    max: 100
}));

// 3. 请求体解析（限制大小）
app.use(express.json({ limit: '100kb' }));
app.use(express.urlencoded({ extended: true, limit: '100kb' }));

// 4. CSRF 保护
app.use(csrf({ cookie: true }));

// 5. 隐藏 Express 信息
app.disable('x-powered-by');
```
""",
)

__all__ = [
    "EXPRESS_SECURITY",
]