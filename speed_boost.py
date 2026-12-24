"""
Модуль ускорения портала ТХ 26-3 (подключается 2 строками в app.py):
    import speed_boost
    speed_boost.attach(app)

Что делает:
1. Gzip-сжатие HTML, CSS, JS и JSON ответов (уменьшает размер передачи на 70–80%).
2. Кэширование картинок и иконок в браузере (7 дней).
3. Безопасный заголовок Cache-Control: no-cache для index.html/app.js/styles.css,
   чтобы обновления всегда подгружались мгновенно без зависшего старого кэша.
"""
import gzip


def attach(flask_app):
    @flask_app.after_request
    def _optimize_response(response):
        from flask import request

        path = request.path or ""
        if any(path.endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".webp", ".svg", ".ico")):
            response.headers["Cache-Control"] = "public, max-age=604800"
        elif path == "/" or any(path.endswith(ext) for ext in (".html", ".js", ".css", ".json")):
            response.headers["Cache-Control"] = "no-cache"

        # Gzip-сжатие для текстовых ответов > 512 байт
        accept = request.headers.get("Accept-Encoding", "")
        if (
            "gzip" in accept
            and response.status_code == 200
            and not response.direct_passthrough
            and "Content-Encoding" not in response.headers
            and response.mimetype in ("text/html", "text/css", "application/javascript", "application/json", "image/svg+xml")
        ):
            raw = response.get_data()
            if len(raw) > 512:
                compressed = gzip.compress(raw, compresslevel=6)
                response.set_data(compressed)
                response.headers["Content-Encoding"] = "gzip"
                response.headers["Content-Length"] = str(len(compressed))
                response.headers["Vary"] = "Accept-Encoding"
        return response
