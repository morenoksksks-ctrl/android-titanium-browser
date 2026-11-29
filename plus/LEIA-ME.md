# Titanium+

Uma versão do [Titanium Browser](https://github.com/jqssun/android-titanium-browser)
(Chromium com extensões, baseado no Vanadium do GrapheneOS) com estes extras:

| Recurso | Como usar |
|---|---|
| **Instalar sites como app (PWA)** sem Google Play | Menu ⋮ → **Instalar app**. O app abre numa janela própria. |
| **Barra do app com extensões** (como o PWA do Brave no PC) | Nos apps instalados aparece uma barra fina com o botão de extensões 🧩 e as extensões fixadas. Dá para desligar em *Titanium+ (extensões e apps)*. |
| **Layout do pop-up das extensões** | Menu ⋮ → **Titanium+ (extensões e apps)**: automático, tamanho normal, tela cheia, painel na parte de baixo ou janela no centro, com altura ajustável. |
| **Bloqueador de anúncios** | uBlock Origin completo (Manifest V2) já vem instalado, e o filtro de conteúdo nativo do Vanadium (EasyList) continua ativo. |

## Baixar

Vá em **Releases** e baixe:

- `TitaniumPlus-…-arm64.apk` para celulares;
- `TitaniumPlus-…-x64.apk` para Chromebooks com Intel/AMD (ex.: HP Elite C1030).

Para atualizar, instale o APK novo por cima do anterior. O app se chama
"Titanium" e tem pacote próprio (`app.titanium.plus`), então pode ficar ao lado
do Titanium original.

## Como é compilado

O GitHub Actions compila sozinho, em etapas de até 6 h nas máquinas gratuitas
(uma compilação completa leva cerca de 8 a 15 h por arquitetura):

- `.github/workflows/titanium-plus.yml` — compila e publica a versão
  (Actions → *Titanium+ compilar* → *Run workflow*).
- `.github/workflows/titanium-plus-update.yml` — todo dia verifica se saiu um
  Chromium/Vanadium novo, puxa as mudanças do Titanium original e começa a
  compilar sozinho.

As mudanças ficam todas em `plus/`:

- `plus/apply.py` — aplica as alterações no código do Chromium. Cada alteração
  procura um trecho exato; se o Chromium mudar, o script para e diz qual
  trecho precisa ser ajustado.
- `plus/java/TitaniumPlusSettings.java` — tela de opções do Titanium+.
- `plus/ubo/bundle_ubo.py` — baixa e empacota o uBlock Origin.
- `plus/ci/` — scripts das etapas de compilação.

Segredos usados pelo Actions (Settings → Secrets → Actions):
`TPLUS_KEYSTORE_B64`, `TPLUS_KEYSTORE_PASS`, `TPLUS_KEY_ALIAS` (assinatura do
APK; se mudarem, é preciso desinstalar e reinstalar) e `UBO_CRX_KEY`
(identidade do uBlock Origin embutido).
