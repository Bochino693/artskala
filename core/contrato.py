"""O CONTRATO DE PRESTAÇÃO DE SERVIÇOS DE FABRICAÇÃO E INSTALAÇÃO DE COMUNICAÇÃO VISUAL.

=========================================================================
O TEXTO DAS CLÁUSULAS ESTÁ AQUI, EM `CLAUSULAS` (logo abaixo), PARA REVISAR.
=========================================================================
São cláusulas comuns de contratos do ramo, escritas para a ArtSkala. NÃO
foram revisadas por advogado: o dono deve ler e, se quiser, levar a um.
Mudar o texto aqui vale para os contratos gerados DEPOIS: o contrato gerado
guarda o texto inteiro no retrato (e no hash), então o que alguém já
assinou nunca muda.

As marcas entre chaves são preenchidas com os dados de cada contrato:
  {total} {total_extenso} {forma_pagamento} {prazo} {data_prevista}
  {garantia_meses} {garantia_extenso} {multa} {multa_extenso}
  {foro} {codigo} {titulo_proposta} {local_instalacao}
Os números de garantia (meses) e multa (%) e a cidade do foro vêm de
Gestão > Dados do contrato.

COMO NA LAZER & SPORT, NADA DE CADASTRO TRAVA O CONTRATO: só a proposta
aprovada e com itens (`pendencias`). O que convém completar (razão social,
CNPJ, representante, pagamento "a combinar") vira aviso no cartão
(`observacoes`), sem segurar o botão. A regra do documento (gerar, link,
assinar) mora em core/documento_assinatura.py.
"""
from __future__ import annotations

from decimal import Decimal

TIPO = "contrato-comunicacao-visual"
VERSAO = "2026-12"      # 2026-12: com as duas testemunhas (core/testemunhas.py)
TITULO = "CONTRATO DE PRESTAÇÃO DE SERVIÇOS DE FABRICAÇÃO E INSTALAÇÃO DE COMUNICAÇÃO VISUAL"
TITULO_CURTO = "Contrato de fabricação e instalação"


# ----------------------------------------------------------------------
# AS CLÁUSULAS (revise aqui)
# Cada seção: título e cláusulas. Cada cláusula: texto e, se tiver,
# parágrafos (lista) e "itens" (o quadro do que será feito, na 1ª).
# ----------------------------------------------------------------------
CLAUSULAS = [
    {"titulo": "DO OBJETO", "clausulas": [
        {"texto": "O objeto deste contrato é a fabricação e a instalação, pela CONTRATADA, das peças de comunicação "
                  "visual descritas no quadro abaixo, conforme a proposta {codigo} ({titulo_proposta}) aprovada pelo "
                  "CONTRATANTE, no seguinte local: {local_instalacao}.",
         "itens": True,
         "paragrafos": [
             "Serviços, materiais ou alterações que não estejam no quadro acima não fazem parte deste contrato "
             "e, se pedidos, serão orçados à parte.",
         ]},
    ]},
    {"titulo": "DO PREÇO E DA FORMA DE PAGAMENTO", "clausulas": [
        {"texto": "Pelo objeto deste contrato, o CONTRATANTE pagará à CONTRATADA o valor total de {total} "
                  "({total_extenso}), da seguinte forma: {forma_pagamento}.",
         "paragrafos": [
             "O valor inclui os materiais, a fabricação, a mão de obra, a instalação e o frete/deslocamento "
             "descritos no quadro da Cláusula 1ª. Taxas "
             "de licenças e alvarás, serviços de terceiros (eletricista, serralheria, andaime ou plataforma "
             "especial) e obras no imóvel não estão incluídos, salvo se constarem do quadro.",
         ]},
    ]},
    {"titulo": "DO PRAZO DE EXECUÇÃO E INSTALAÇÃO", "clausulas": [
        {"texto": "O prazo para a fabricação e a instalação é de {prazo}, contado a partir do que acontecer por "
                  "último: (a) a aprovação da arte/layout final pelo CONTRATANTE; ou (b) a confirmação do pagamento "
                  "combinado para o início dos trabalhos (entrada ou sinal, quando houver).{data_prevista}",
         "paragrafos": [
             "O prazo fica suspenso enquanto o CONTRATANTE não aprovar a arte ou não liberar o local, e enquanto "
             "chuva, vento forte ou outra condição tornar a instalação insegura, bem como em caso fortuito ou de "
             "força maior. A nova data será combinada entre as partes.",
             "Se a instalação não puder ser feita no dia agendado por motivo do CONTRATANTE (local fechado, sem "
             "acesso, sem energia ou sem estrutura), a nova visita poderá ser cobrada à parte.",
         ]},
    ]},
    {"titulo": "DA APROVAÇÃO DA ARTE", "clausulas": [
        {"texto": "Antes da produção, a CONTRATADA apresentará a arte/layout (textos, cores, medidas, logotipos e "
                  "posição) para aprovação do CONTRATANTE, que será dada por escrito, inclusive por WhatsApp ou "
                  "e-mail. A produção só começa depois dessa aprovação.",
         "paragrafos": [
             "Depois da aprovação, a CONTRATADA não responde por erros de texto, grafia, telefone, medidas ou "
             "cores que já constavam da arte aprovada. Alteração pedida depois da aprovação pode gerar custo e "
             "novo prazo.",
             "O CONTRATANTE declara ter o direito de usar as marcas, logotipos, imagens e textos que fornecer, "
             "e responde por esse uso perante terceiros.",
             "Pequenas variações de tonalidade entre a tela, a prova e o material final são próprias dos "
             "processos de impressão e dos materiais e não caracterizam defeito.",
         ]},
    ]},
    {"titulo": "DAS OBRIGAÇÕES DO CONTRATANTE", "clausulas": [
        {"texto": "Cabe ao CONTRATANTE: (a) fornecer as informações, os arquivos e as aprovações nos prazos "
                  "combinados; (b) garantir acesso livre e seguro ao local da instalação na data agendada, com "
                  "alguém para receber a equipe; (c) disponibilizar ponto de energia elétrica no local quando a "
                  "peça for iluminada ou a instalação exigir, e a estrutura (parede, fachada, laje, marquise) em "
                  "condições de receber a fixação; (d) obter e pagar, antes da instalação, as licenças, "
                  "autorizações e alvarás exigidos pela Prefeitura (inclusive as regras de publicidade ao ar livre "
                  "do município), pelo condomínio, shopping ou proprietário do imóvel; (e) pagar nas datas "
                  "combinadas.",
         "paragrafos": [
             "A CONTRATADA não responde por multas, embargos ou retirada da peça determinados por órgão "
             "público, condomínio ou proprietário do imóvel por falta de licença ou autorização a cargo do "
             "CONTRATANTE.",
         ]},
    ]},
    {"titulo": "DAS OBRIGAÇÕES DA CONTRATADA", "clausulas": [
        {"texto": "Cabe à CONTRATADA: (a) fabricar as peças com materiais adequados e conforme a arte aprovada; "
                  "(b) instalá-las no local combinado, com equipe própria ou contratada e com os equipamentos de "
                  "segurança necessários; (c) cumprir os prazos deste contrato; (d) retirar do local os resíduos da "
                  "instalação; (e) responder pelos danos que a sua equipe causar ao imóvel ou a terceiros durante "
                  "a instalação, quando comprovada a sua culpa."},
    ]},
    {"titulo": "DA GARANTIA", "clausulas": [
        {"texto": "A CONTRATADA garante as peças e a instalação contra defeitos de fabricação e de fixação por "
                  "{garantia_meses} ({garantia_extenso}) meses, contados da instalação. Componentes elétricos e "
                  "eletrônicos (LEDs, fontes, reatores e lâmpadas) têm a garantia dos seus fabricantes, nunca "
                  "inferior a 90 (noventa) dias.",
         "paragrafos": [
             "A garantia não cobre: (a) mau uso, impacto, vandalismo ou acidente; (b) intempéries extremas e "
             "fenômenos naturais, como vendaval, granizo, raio e enchente, e demais casos fortuitos ou de força "
             "maior; (c) intervenção, reparo, remoção ou alteração feitos por terceiros sem autorização da "
             "CONTRATADA; (d) o desgaste natural dos materiais, como o desbotamento de cores e o envelhecimento "
             "de lonas, adesivos e pinturas pela exposição ao sol e ao tempo; (e) problemas na rede elétrica ou "
             "na estrutura do imóvel.",
             "Para usar a garantia, o CONTRATANTE avisa a CONTRATADA por escrito; a CONTRATADA fará a vistoria "
             "e, sendo o caso, o reparo ou a troca da parte com defeito.",
         ]},
    ]},
    {"titulo": "DA DESISTÊNCIA E DA MULTA", "clausulas": [
        {"texto": "Por se tratar de peças feitas sob medida e com a identidade visual do CONTRATANTE, a desistência "
                  "do CONTRATANTE depois da assinatura obriga-o a pagar multa de {multa}% ({multa_extenso} por "
                  "cento) do valor total deste contrato, além de ressarcir os materiais já comprados e os serviços "
                  "já executados até o aviso de desistência; a CONTRATADA pode descontar esses valores do que já "
                  "tiver recebido.",
         "paragrafos": [
             "Fica resguardado o direito de arrependimento do art. 49 do Código de Defesa do Consumidor, quando "
             "aplicável à contratação.",
             "A desistência da CONTRATADA sem justa causa obriga-a a devolver os valores recebidos, corrigidos, "
             "mais multa no mesmo percentual.",
         ]},
    ]},
    {"titulo": "DA INADIMPLÊNCIA", "clausulas": [
        {"texto": "O atraso no pagamento sujeita o CONTRATANTE a multa de 2% (dois por cento) sobre o valor em "
                  "atraso, juros de 1% (um por cento) ao mês e correção monetária pelo IPCA, e permite à "
                  "CONTRATADA suspender a fabricação ou a instalação até a regularização, prorrogando-se o prazo "
                  "pelo mesmo período.",
         "paragrafos": [
             "Aceitar um pagamento em atraso é mera tolerância da CONTRATADA e não altera as demais condições "
             "deste contrato.",
         ]},
    ]},
    {"titulo": "DA RESCISÃO", "clausulas": [
        {"texto": "Este contrato pode ser rescindido: (a) por acordo entre as partes, por escrito; (b) por "
                  "qualquer das partes, se a outra descumprir obrigação deste contrato e não a corrigir em 10 "
                  "(dez) dias depois de avisada por escrito; (c) em caso de falência, recuperação judicial ou "
                  "insolvência de qualquer das partes. Na rescisão por culpa, aplica-se à parte que lhe der causa "
                  "o previsto na cláusula da desistência e da multa."},
    ]},
    {"titulo": "DISPOSIÇÕES GERAIS", "clausulas": [
        {"texto": "As partes reconhecem como válida a assinatura eletrônica deste contrato feita pelo link enviado "
                  "pela CONTRATADA, com o registro de data, hora, endereço IP, aparelho e o código de integridade "
                  "(SHA-256) do documento, nos termos do art. 10, § 2º, da Medida Provisória nº 2.200-2/2001. "
                  "Avisos e aprovações entre as partes podem ser feitos pelo WhatsApp ou e-mail informados neste "
                  "contrato."},
    ]},
    {"titulo": "DO FORO", "clausulas": [
        {"texto": "Fica eleito o foro da Comarca de {foro} para resolver qualquer questão oriunda deste contrato, "
                  "ressalvado ao CONTRATANTE consumidor o direito de propor a ação no foro do seu domicílio."},
    ]},
]

PREAMBULO = (
    "Pelo presente instrumento particular, de um lado {contratada}, doravante denominada CONTRATADA; e, de outro "
    "lado, {contratante}, doravante denominado(a) CONTRATANTE, têm entre si justo e contratado o presente "
    "contrato de prestação de serviços de fabricação e instalação de comunicação visual, que se regerá pelas "
    "cláusulas seguintes."
)
FECHO = ("E, por estarem de acordo, as partes assinam este contrato eletronicamente, juntamente com as duas "
         "testemunhas abaixo identificadas, que também o assinam eletronicamente.")


# ----------------------------------------------------------------------
# por extenso
# ----------------------------------------------------------------------
_UNIDADES = ("zero", "um", "dois", "três", "quatro", "cinco", "seis", "sete", "oito", "nove", "dez", "onze",
             "doze", "treze", "catorze", "quinze", "dezesseis", "dezessete", "dezoito", "dezenove")
_DEZENAS = ("", "", "vinte", "trinta", "quarenta", "cinquenta", "sessenta", "setenta", "oitenta", "noventa")
_CENTENAS = ("", "cento", "duzentos", "trezentos", "quatrocentos", "quinhentos", "seiscentos", "setecentos",
             "oitocentos", "novecentos")
_MESES = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
          "novembro", "dezembro")


def _ate_mil(n):
    if n == 100:
        return "cem"
    partes = []
    centena, resto = divmod(n, 100)
    if centena:
        partes.append(_CENTENAS[centena])
    if resto:
        if resto < 20:
            partes.append(_UNIDADES[resto])
        else:
            dezena, unidade = divmod(resto, 10)
            partes.append(_DEZENAS[dezena] + (f" e {_UNIDADES[unidade]}" if unidade else ""))
    return " e ".join(partes)


def numero_por_extenso(numero) -> str:
    """45 -> "quarenta e cinco"; 1500 -> "mil e quinhentos"; 2_000_000 -> "dois milhões"."""
    numero = int(numero)
    if numero == 0:
        return "zero"
    grupos = []
    for escala, singular, plural in ((10 ** 9, "bilhão", "bilhões"), (10 ** 6, "milhão", "milhões"),
                                     (10 ** 3, "mil", "mil"), (1, "", "")):
        quantos, numero = divmod(numero, escala)
        if not quantos:
            continue
        if escala == 1:
            texto = _ate_mil(quantos)
        elif escala == 1000:
            texto = "mil" if quantos == 1 else f"{_ate_mil(quantos)} mil"
        else:
            texto = f"{numero_por_extenso(quantos)} {singular if quantos == 1 else plural}"
        grupos.append((quantos, texto))
    saida = grupos[0][1]
    for posicao, (quantos, texto) in enumerate(grupos[1:], start=1):
        ultimo = posicao == len(grupos) - 1
        saida += (" e " if ultimo and (quantos < 100 or quantos % 100 == 0) else " ") + texto
    return saida


def reais_por_extenso(valor) -> str:
    valor = Decimal(valor or 0).quantize(Decimal("0.01"))
    inteiro = int(valor)
    centavos = int((valor - inteiro) * 100)
    partes = []
    if inteiro:
        texto = numero_por_extenso(inteiro)
        if inteiro >= 10 ** 6 and inteiro % 10 ** 6 == 0:
            texto += " de"
        partes.append(texto + (" real" if inteiro == 1 else " reais"))
    if centavos:
        partes.append(numero_por_extenso(centavos) + (" centavo" if centavos == 1 else " centavos"))
    return " e ".join(partes) if partes else "zero real"


def data_por_extenso(data) -> str:
    dia = "1º" if data.day == 1 else str(data.day)
    return f"{dia} de {_MESES[data.month - 1]} de {data.year}"


# ----------------------------------------------------------------------
# montar o texto
# ----------------------------------------------------------------------
def _limpo(texto):
    return " ".join(str(texto or "").split())


def qualificacao_contratada(c: dict) -> str:
    nome = c.get("razao_social") or c.get("nome_fantasia") or "a CONTRATADA"
    partes = [nome]
    if c.get("nome_fantasia") and c["nome_fantasia"] != nome:
        partes.append(f"nome fantasia {c['nome_fantasia']}")
    if c.get("cnpj"):
        partes.append(f"inscrita no CNPJ sob o nº {c['cnpj']}")
    if c.get("endereco_sede"):
        partes.append(f"com sede na {c['endereco_sede']}")
    texto = ", ".join(partes)
    if c.get("representante_nome"):
        rep = c["representante_nome"]
        if c.get("representante_rg"):
            rep += f", portador(a) do RG nº {c['representante_rg']}"
        if c.get("representante_endereco"):
            rep += f", residente na {c['representante_endereco']}"
        texto += f", neste ato representada por {rep}"
    else:
        texto += ", neste ato representada por seu representante legal"
    return texto


def qualificacao_contratante(c: dict) -> str:
    partes = [c.get("nome") or "o CONTRATANTE"]
    rotulo = "CNPJ" if len("".join(ch for ch in c.get("documento", "") if ch.isdigit())) == 14 else "CPF"
    if c.get("documento"):
        partes.append(f"inscrito(a) no {rotulo} sob o nº {c['documento']}")
    else:
        partes.append("com CPF/CNPJ informado na assinatura eletrônica")
    if c.get("endereco"):
        partes.append(f"com endereço em {c['endereco']}")
    return ", ".join(partes)


def secoes(valores: dict) -> list[dict]:
    """As cláusulas com os dados do contrato, numeradas (1ª, 2ª...)."""
    saida, numero = [], 0
    for secao in CLAUSULAS:
        clausulas = []
        for c in secao["clausulas"]:
            numero += 1
            paragrafos = c.get("paragrafos", [])
            rotulos = (["Parágrafo único."] if len(paragrafos) == 1 else
                       [f"§ {i}º" for i in range(1, len(paragrafos) + 1)])
            clausulas.append({
                "numero": numero,
                "rotulo": f"Cláusula {numero}ª.",
                "texto": c["texto"].format(**valores),
                "itens": bool(c.get("itens")),
                "paragrafos": [{"rotulo": r, "texto": p.format(**valores)} for r, p in zip(rotulos, paragrafos)],
            })
        saida.append({"titulo": secao["titulo"], "clausulas": clausulas})
    return saida


def pendencias(orcamento, dados=None) -> list[str]:
    """O que IMPEDE o contrato de sair: só a proposta não aprovada ou sem itens."""
    falta = []
    if orcamento.status != "APROVADO":
        falta.append(f"o orçamento precisa estar aprovado (hoje: {orcamento.get_status_display()})")
    if not orcamento.itens.exists():
        falta.append("o orçamento não tem itens")
    return falta


def observacoes(orcamento, dados) -> list[str]:
    """O que convém saber antes de mandar (nada disso trava o contrato)."""
    saida = []
    recomendado = dados.faltando_recomendado()
    if recomendado:
        saida.append("Dados do contrato em branco (" + ", ".join(recomendado) + "): o contrato sai com o nome "
                     "fantasia e “seu representante legal”.")
    if orcamento.forma_pagamento == "A_COMBINAR":
        saida.append("Forma de pagamento “A combinar”: a Cláusula 2ª sai “conforme combinado entre as partes”.")
    if not (orcamento.prazo_execucao or "").strip():
        saida.append("Sem prazo de execução: a Cláusula 3ª sai “a ser combinado entre as partes”.")
    return saida
