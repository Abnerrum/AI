"""Gera a linha de usuario/senha (.htpasswd, formato apr1) para proteger uma pasta no Hostinger.

Uso: dar dois cliques em gerar_htpasswd.bat. A senha e digitada aqui e nao aparece na tela.
O arquivo .htpasswd e salvo na pasta anexos\\htpasswd do projeto (nunca guarda a senha, so o hash).
"""
import getpass
import hashlib
import os
import secrets
import sys

ITOA64 = './0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'


def _to64(v, n):
    out = ''
    for _ in range(n):
        out += ITOA64[v & 0x3F]
        v >>= 6
    return out


def apr1(password, salt):
    pw = password.encode('utf-8')
    sl = salt.encode('ascii')
    magic = b'$apr1$'
    ctx = pw + magic + sl
    final = hashlib.md5(pw + sl + pw).digest()
    pl = len(pw)
    while pl > 0:
        ctx += final[:min(16, pl)]
        pl -= 16
    i = len(pw)
    while i:
        ctx += b'\x00' if i & 1 else pw[:1]
        i >>= 1
    final = hashlib.md5(ctx).digest()
    for i in range(1000):
        c = pw if i & 1 else final
        if i % 3:
            c += sl
        if i % 7:
            c += pw
        c += final if i & 1 else pw
        final = hashlib.md5(c).digest()
    out = ''
    for a, b, c in ((0, 6, 12), (1, 7, 13), (2, 8, 14), (3, 9, 15), (4, 10, 5)):
        out += _to64((final[a] << 16) | (final[b] << 8) | final[c], 4)
    out += _to64(final[11], 2)
    return '$apr1$' + salt + '$' + out


def _autoteste():
    # vetor de teste da documentacao do Apache
    esperado = '$apr1$r31.....$HqJZimcKQFAMYayBlzkrA/'
    return apr1('myPassword', 'r31.....') == esperado


if __name__ == '__main__':
    if not _autoteste():
        print('Falha no autoteste do algoritmo. Nada foi gerado.')
        sys.exit(1)
    usuario = input('Usuario do painel (sem espacos): ').strip()
    if not usuario or ' ' in usuario or ':' in usuario:
        print('Usuario invalido.')
        sys.exit(1)
    s1 = getpass.getpass('Senha (nao aparece ao digitar): ')
    s2 = getpass.getpass('Repita a senha: ')
    if s1 != s2 or len(s1) < 10:
        print('As senhas nao conferem ou tem menos de 10 caracteres.')
        sys.exit(1)
    salt = ''.join(secrets.choice(ITOA64[2:]) for _ in range(8))
    linha = '%s:%s\n' % (usuario, apr1(s1, salt))
    pasta = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'anexos', 'htpasswd')
    os.makedirs(pasta, exist_ok=True)
    destino = os.path.join(pasta, '.htpasswd')
    with open(destino, 'w', encoding='ascii', newline='\n') as f:
        f.write(linha)
    print('Pronto. Arquivo gerado em:', destino)
    print('Volte ao chat e escreva "gerei".')
