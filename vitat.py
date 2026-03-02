from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select
from bs4 import BeautifulSoup
import time
import re
import csv
import os
import uuid
from datetime import datetime, timezone

# --- CONFIGURAÇÕES INICIAIS ---
arquivo_entrada = 'alimentos_pesquisa.txt'
arquivo_saida = 'banco_nutricional.csv'
user_id_padrao = '6f0a4334-e3ee-45ab-81c9-641019c1fd14'

if not os.path.exists(arquivo_entrada):
    print(f"❌ Erro: O arquivo '{arquivo_entrada}' não foi encontrado.")
    exit()

with open(arquivo_entrada, 'r', encoding='utf-8') as f:
    lista_pesquisa = [linha.strip() for linha in f if linha.strip()]

print(f"📋 Alimentos para processar: {len(lista_pesquisa)}")
navegador = webdriver.Chrome()

# --- FUNÇÃO DE EXTRAÇÃO COM PRECISÃO DECIMAL ---
def extrair_e_calcular_100g(texto_bruto, nome_nutriente):
    # Limpa o texto para focar no número
    texto_limpo = texto_bruto.lower().replace(nome_nutriente.lower(), "").split('%')[0]
    
    # Regex aprimorada: captura dígitos seguidos opcionalmente por vírgula/ponto e mais dígitos
    match = re.search(r'(\d+[\.,]\d+|\d+)', texto_limpo)
    
    if match:
        numero_str = match.group(1).replace(',', '.') # Padroniza para float do Python
        try:
            valor_1g = float(numero_str)
            return valor_1g * 100.0
        except ValueError:
            return 0.0
    return 0.0

# Definição das colunas do seu Banco de Dados
campos = ['id', 'nome', 'marca', 'porcao_base_g', 'kcal', 'carbo', 'prot', 'gord', 'fibra', 'sodio', 'user_id', 'is_verified', 'created_at', 'imagem_url']

with open(arquivo_saida, 'w', newline='', encoding='utf-8') as csvfile:
    writer = csv.DictWriter(csvfile, fieldnames=campos, delimiter=',')
    writer.writeheader()

    for termo in lista_pesquisa:
        print(f"🔍 Processando: '{termo}'...")
        try:
            navegador.get(f"https://vitat.com.br/alimentacao/busca-de-alimentos/busca/?q={termo}")
            time.sleep(3) 
            
            links = navegador.find_elements(By.XPATH, "//a[contains(@href, '/alimentos/')]")
            if not links:
                print(f"⚠️ Pulo: '{termo}' não encontrado.")
                continue
                
            link_final = links[0].get_attribute('href')
            navegador.get(link_final)
            time.sleep(3)
            
            # Interação com a calculadora para fixar 1 grama
            try:
                dropdown = Select(navegador.find_element(By.TAG_NAME, "select"))
                for opcao in dropdown.options:
                    if "grama" in opcao.text.lower() or opcao.text.lower() == "g":
                        dropdown.select_by_visible_text(opcao.text)
                        break
                
                qtd_input = navegador.find_element(By.XPATH, "//input[not(@type='hidden')]")
                navegador.execute_script("arguments[0].value = '';", qtd_input)
                qtd_input.send_keys("1")
                
                btn = navegador.find_element(By.XPATH, "//*[contains(text(), 'Calcular')]")
                navegador.execute_script("arguments[0].click();", btn)
                time.sleep(3) 
            except:
                print(f"⚠️ Erro de interface em '{termo}'. Tentando extrair valor atual.")

            soup = BeautifulSoup(navegador.page_source, 'html.parser')
            nome_vitat = soup.find('h1').text.strip() if soup.find('h1') else termo
            
            # Captura da Imagem
            img_url = ""
            img_tag = soup.find('img', alt=lambda v: v and nome_vitat.lower() in v.lower())
            if img_tag:
                img_url = img_tag.get('src') or img_tag.get('data-src')
                if img_url and img_url.startswith('/'):
                    img_url = f"https://vitat.com.br{img_url}"

            # Montagem da linha do BD
            dados = {
                'id': str(uuid.uuid4()),
                'nome': nome_vitat,
                'marca': '',
                'porcao_base_g': '100.00',
                'kcal': '0.00', 'carbo': '0.00', 'prot': '0.00', 'gord': '0.00', 'fibra': '0.00', 'sodio': '0.00',
                'user_id': user_id_padrao,
                'is_verified': 'false',
                'created_at': datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S.%f+00'),
                'imagem_url': img_url
            }
            
            elementos_tabela = soup.find_all(['div', 'li', 'tr', 'td'])
            mapping = {
                "calorias (valor energético)": "kcal",
                "carboidratos": "carbo",
                "proteínas": "prot",
                "gorduras totais": "gord",
                "fibra alimentar": "fibra",
                "sódio": "sodio"
            }

            for el in elementos_tabela:
                txt = el.text.lower()
                for chave, coluna in mapping.items():
                    if chave in txt and "líquidos" not in txt and len(txt) < 50:
                        val = extrair_e_calcular_100g(el.text, chave)
                        if dados[coluna] == "0.00": # Evita sobrescrever se houver duplicatas
                            dados[coluna] = f"{val:.2f}"

            writer.writerow(dados)
            print(f"✅ Sucesso: {nome_vitat} | Prot: {dados['prot']}")
            
        except Exception as e:
            print(f"❌ Erro em '{termo}': {e}")

navegador.quit()
print("🏁 Arquivo 'banco_nutricional.csv' atualizado com sucesso!")
