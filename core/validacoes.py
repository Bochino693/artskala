"""CPF, CNPJ, telefone e e-mail no formato brasileiro, num lugar só.

Tudo é conferido pelos dígitos, sem consulta externa: pega erro de digitação
e número inventado, mas não diz se o CPF/CNPJ está regular na Receita.

    somente_digitos("(11) 98765-4321")   -> "11987654321"
    documento_valido("529.982.247-25")   -> True
    formatar_documento("52998224725")    -> "529.982.247-25"
    mascarar_documento("52998224725")    -> "529.***.***-25"   (páginas públicas)
    formatar_telefone("11987654321")     -> "(11) 98765-4321"
"""
from __future__ import annotations

import re


def somente_digitos(valor) -> str:
    return re.sub(r"\D", "", str(valor or ""))


def _digito(valores, pesos) -> int:
    resto = sum(v * p for v, p in zip(valores, pesos)) % 11
    return 0 if resto < 2 else 11 - resto


def cpf_valido(valor) -> bool:
    numero = somente_digitos(valor)
    if len(numero) != 11 or len(set(numero)) == 1:
        return False
    base = [int(c) for c in numero[:9]]
    primeiro = _digito(base, range(10, 1, -1))
    segundo = _digito(base + [primeiro], range(11, 1, -1))
    return numero[-2:] == f"{primeiro}{segundo}"


def cnpj_valido(valor) -> bool:
    numero = somente_digitos(valor)
    if len(numero) != 14 or len(set(numero)) == 1:
        return False
    base = [int(c) for c in numero[:12]]
    primeiro = _digito(base, (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2))
    segundo = _digito(base + [primeiro], (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2))
    return numero[-2:] == f"{primeiro}{segundo}"


def documento_valido(valor) -> bool:
    numero = somente_digitos(valor)
    if len(numero) == 11:
        return cpf_valido(numero)
    if len(numero) == 14:
        return cnpj_valido(numero)
    return False


def tipo_documento(valor) -> str:
    numero = somente_digitos(valor)
    if len(numero) == 11:
        return "CPF"
    if len(numero) == 14:
        return "CNPJ"
    return "CPF ou CNPJ"


def formatar_documento(valor) -> str:
    numero = somente_digitos(valor)
    if len(numero) == 11:
        return f"{numero[:3]}.{numero[3:6]}.{numero[6:9]}-{numero[9:]}"
    if len(numero) == 14:
        return f"{numero[:2]}.{numero[2:5]}.{numero[5:8]}/{numero[8:12]}-{numero[12:]}"
    return str(valor or "").strip()


def mascarar_documento(valor) -> str:
    """Esconde o miolo do CPF/CNPJ (para páginas abertas pelo link)."""
    numero = somente_digitos(valor)
    if len(numero) == 11:
        return f"{numero[:3]}.***.***-{numero[-2:]}"
    if len(numero) == 14:
        return f"{numero[:2]}.***.***/****-{numero[-2:]}"
    return ""


def telefone_valido(valor) -> bool:
    numero = somente_digitos(valor)
    if numero.startswith("55") and len(numero) in (12, 13):
        numero = numero[2:]
    return len(numero) in (10, 11) and not numero.startswith("0")


def telefone_nacional(valor) -> str:
    """Só os dígitos com DDD, sem o 55 do país."""
    numero = somente_digitos(valor)
    if numero.startswith("55") and len(numero) in (12, 13):
        numero = numero[2:]
    return numero


def formatar_telefone(valor) -> str:
    numero = telefone_nacional(valor)
    if len(numero) == 11:
        return f"({numero[:2]}) {numero[2:7]}-{numero[7:]}"
    if len(numero) == 10:
        return f"({numero[:2]}) {numero[2:6]}-{numero[6:]}"
    return str(valor or "").strip()


def whatsapp_internacional(valor) -> str:
    """"(11) 98765-4321" -> "5511987654321" (para o wa.me). "" se não for telefone."""
    numero = telefone_nacional(valor)
    return "55" + numero if len(numero) in (10, 11) else ""


def formatar_cep(valor) -> str:
    numero = somente_digitos(valor)
    return f"{numero[:5]}-{numero[5:]}" if len(numero) == 8 else str(valor or "").strip()


def email_normalizado(valor) -> str:
    return str(valor or "").strip().lower()


UFS = frozenset("AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split())


def uf_valida(valor) -> bool:
    return str(valor or "").strip().upper() in UFS
