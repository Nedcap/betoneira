import functions_framework
import requests
import base64
import pypdfium2 as pdfium
from io import BytesIO
from flask import jsonify
import urllib.parse

# Nossa senha de proteção
TOKEN_SECRETO = "multisaude_v8_ninja"

@functions_framework.http
def converter_pdf(request):
    """
    Recebe um JSON com {"url": "...", "token": "...", "max_pages": 20}
    Retorna {"imagens": ["base64...", "base64..."]}
    """
    req_json = request.get_json(silent=True)
    
    # 1. Validação de Segurança
    if not req_json or req_json.get("token") != TOKEN_SECRETO:
        return jsonify({"error": "Acesso Negado ou Token Inválido"}), 403
        
    url = req_json.get("url")
    if not url:
        return jsonify({"error": "Nenhuma URL fornecida"}), 400
        
    # Corrige problemas de URL com espaços e acentos (ex: "13ª ALTERAÇÃO.pdf")
    # Mantém o scheme (https://) e faz o encode do resto
    url_parts = urllib.parse.urlsplit(url)
    safe_path = urllib.parse.quote(url_parts.path)
    safe_url = urllib.parse.urlunsplit((url_parts.scheme, url_parts.netloc, safe_path, url_parts.query, url_parts.fragment))
        
    max_pages = req_json.get("max_pages", 20)

    try:
        # 2. Baixa o arquivo do Cloudflare R2
        resposta = requests.get(safe_url, timeout=15)
        resposta.raise_for_status()
        pdf_bytes = resposta.content
        
        # 🛡️ ESCUDO 1: Arquivo Vazio (0 bytes)
        if len(pdf_bytes) == 0:
            return jsonify({"error": "O arquivo foi baixado, mas possui 0 bytes. Verifique o upload."}), 400
            
        # 🛡️ ESCUDO 2: Verificação de Assinatura PDF (Magic Bytes)
        if not pdf_bytes.startswith(b'%PDF'):
            # Pega os primeiros 100 caracteres para a gente ver o que o Cloudflare realmente mandou (geralmente é um XML de erro)
            amostra_erro = pdf_bytes[:100].decode('utf-8', errors='ignore').replace('\n', ' ')
            return jsonify({"error": f"O link não retornou um PDF válido. Retorno do servidor: {amostra_erro}"}), 400
        
        # 3. Transforma o PDF em Imagens
        pdf = pdfium.PdfDocument(pdf_bytes)
        b64_list = []
        
        limite = min(len(pdf), max_pages)
        for i in range(limite):
            pagina = pdf[i]
            bitmap = pagina.render(scale=2.0)
            pil_image = bitmap.to_pil()
            
            buf = BytesIO()
            pil_image.save(buf, format="JPEG", quality=85)
            b64_str = base64.b64encode(buf.getvalue()).decode('utf-8')
            b64_list.append(b64_str)
            
        return jsonify({"imagens": b64_list}), 200

    except requests.exceptions.RequestException as e:
        return jsonify({"error": f"Falha ao fazer o download do Cloudflare: {str(e)}"}), 500
    except Exception as e:
        return jsonify({"error": f"Falha na conversão da imagem: {str(e)}"}), 500