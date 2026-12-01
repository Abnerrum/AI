<?php
header('Content-Type: text/html; charset=utf-8');
?>
<!DOCTYPE html>
<html lang="pt-BR">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>PrimeServer — Grupo Núcleo</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: system-ui, -apple-system, sans-serif; background: #0f172a; color: #e2e8f0; min-height: 100vh; display: flex; align-items: center; justify-content: center; }
        .container { max-width: 600px; width: 90%; padding: 2rem; }
        h1 { font-size: 1.8rem; margin-bottom: 0.5rem; color: #38bdf8; }
        .subtitle { color: #94a3b8; margin-bottom: 2rem; }
        .services { display: flex; flex-direction: column; gap: 1rem; }
        .service { background: #1e293b; border: 1px solid #334155; border-radius: 12px; padding: 1.2rem; display: flex; align-items: center; gap: 1rem; }
        .service .icon { font-size: 2rem; width: 48px; text-align: center; }
        .service .info h3 { font-size: 1rem; color: #f1f5f9; }
        .service .info p { font-size: 0.85rem; color: #94a3b8; }
        .service .status { margin-left: auto; background: #065f46; color: #34d399; padding: 0.25rem 0.75rem; border-radius: 999px; font-size: 0.75rem; font-weight: 600; }
        a.service { text-decoration: none; transition: border-color 0.2s; }
        a.service:hover { border-color: #38bdf8; }
        .footer { margin-top: 2rem; text-align: center; color: #475569; font-size: 0.8rem; }
    </style>
</head>
<body>
    <div class="container">
        <h1>PrimeServer</h1>
        <p class="subtitle">Grupo Núcleo — Painel de Serviços</p>
        <div class="services">
            <div class="service">
                <div class="icon">&#x1f418;</div>
                <div class="info">
                    <h3>PHP <?= PHP_VERSION ?></h3>
                    <p>PDO SQLite: <?= extension_loaded('pdo_sqlite') ? 'Ativo' : 'Inativo' ?></p>
                </div>
                <span class="status">Ativo</span>
            </div>
            <a class="service" href="/api/" target="_blank">
                <div class="icon">&#x1f40d;</div>
                <div class="info">
                    <h3>Python — FastAPI</h3>
                    <p>Rota: /api/</p>
                </div>
                <span class="status">Ativo</span>
            </a>
            <a class="service" href="/java/" target="_blank">
                <div class="icon">&#x2615;</div>
                <div class="info">
                    <h3>Java — HTTP Server</h3>
                    <p>Rota: /java/</p>
                </div>
                <span class="status">Ativo</span>
            </a>
        </div>
        <p class="footer">Nginx reverse proxy · Porta 80</p>
    </div>
</body>
</html>
