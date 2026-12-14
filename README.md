# comex-analyzer

Analisador em Python dos **dados abertos do Comex Stat** (MDIC), a base oficial de exportações e
importações brasileiras. Carrega os arquivos em um banco local (DuckDB) e responde, pela linha de
comando, perguntas de quem trabalha com comércio exterior, em especial **prospecção**:

- Quais NCMs mais cresceram entre dois anos, em uma UF, porto ou via de transporte?
- Como se divide o transporte (marítimo, aéreo, rodoviário...) de um fluxo, UF ou produto?
- Quais são os principais países de origem ou destino de um NCM?

Feito por alguém que trabalhou ~10 anos com logística internacional (DSV, Agility, KPM): as
perguntas e os cuidados abaixo vêm da rotina de cotação e prospecção, não só do código.

## Uso

```bash
python3.12 -m venv .venv   # Python 3.11 ou mais novo && source .venv/bin/activate
pip install -e ".[dev]"

comex carregar                              # lê dados/brutos e dados/tabelas
comex info                                  # anos e meses disponíveis
comex crescimento EXP 2025 2026 --uf PR     # NCMs que mais cresceram
comex modal IMP 2025                        # divisão por via de transporte
comex paises IMP 8517 2025                  # origens de um NCM (aceita prefixo)
```

Filtros: `--uf`, `--urf` (código do porto/aeroporto/fronteira), `--via`, `--meses 1-6`,
`--min-fob`, `--limite`.

### Exemplo real (dados do MDIC até nov/2026)

```
$ comex crescimento EXP 2025 2026 --uf PR --limite 5
EXP 2025 -> 2026, meses 1 a 11 (US$ FOB)

ncm       descricao                                                          fob_base       fob_comp  variacao_abs  variacao_pct
--------  ------------------------------------------------------------  -------------  -------------  ------------  ------------
15071000  Óleo de soja, em bruto, mesmo degomado                          439.114.871    911.223.541   472.108.670         107,5
12019000  Soja, mesmo triturada, exceto para semeadura                  4.321.518.114  4.697.052.798   375.534.684           8,7
02071413  Asas não desossadas de galinha, comestíveis, congelados         270.366.444    503.554.305   233.187.861          86,2
23040090  Bagaços e outros resíduos sólidos, da extração do óleo de s…  1.015.218.085  1.243.095.628   227.877.543          22,4
02071423  Coxas com sobrecoxas desossadas de galinha, comestíveis, co…    410.864.280    584.063.337   173.199.057          42,2
```

## Painel

```bash
pip install -e ".[painel]"
comex painel            # abre http://localhost:8501
```

Cabeçalho com a cobertura dos dados, números principais, três destaques em uma frase cada (maior alta, maior queda e via dominante) e cinco abas: **crescimento por NCM** (maiores altas
e quedas), **por UF**, **modal de transporte**, **países** de origem/destino e **evolução mensal**.
Os filtros (fluxo, anos, UF, FOB mínimo) ficam na lateral, e todo gráfico tem tooltip e uma tabela
com os números exatos.

**O painel é clicável:**

- **Clique numa barra do ranking** e abre a *ficha do produto*: valor nos dois anos, evolução mês a
  mês, principais países e vias de transporte daquele NCM. (Há também um seletor, para quem usa
  teclado ou leitor de tela.)
- **Na aba "Por UF", clique numa UF** e o painel inteiro passa a considerar só aquele estado. Se uma
  ficha estiver aberta, o ranking de UFs mostra de onde sai aquele produto.
- **Links compartilháveis:** os filtros ficam na URL com códigos curtos, por exemplo
  `?fluxo=IMP&uf=SP&base=2024&produto=27101921`. Valores inválidos na URL são ignorados.
- Na evolução mensal, passar o mouse destaca o mês e compara os anos.
- **Animações discretas:** os números principais contam até o valor, cartões e gráficos entram
  suavemente e as barras ganham contorno ao passar o mouse. Tudo respeita a preferência do sistema
  por menos movimento (nesse caso nada se move).
- **Copiar link desta visão**, na barra lateral, copia a URL com os filtros atuais.
- **Barra única de busca de produto** (modal, países e evolução mensal): digite “soja”, “carro” ou
  “8517” e as sugestões aparecem ali mesmo, com o nome oficial completo; ao escolher, o nome
  substitui o texto. Os resultados vêm dos que mais movimentam valor, e apelidos comuns (“carro”,
  “moto”) são traduzidos para o termo oficial da nomenclatura (“automóveis”, “motocicletas”). Usa o
  componente [streamlit-searchbox](https://github.com/m-wrzr/streamlit-searchbox) (MIT).

![Visão geral: cabeçalho, números principais e destaques](docs/painel-visao-geral.jpg)

![Quem mais mudou: ranking clicável de crescimento por NCM](docs/painel-crescimento.jpg)

![Ficha do produto aberta ao clicar numa barra: soja (NCM 12019000)](docs/painel-ficha.jpg)

![Por UF: de onde sai a soja](docs/painel-por-uf.jpg)

![Barra de busca: "carro passageiros" sugere os produtos com o nome oficial](docs/painel-busca.jpg)

![Com quem: países de destino de automóveis de passeio](docs/painel-paises.jpg)

Escolhas de desenho: o período comparado é mostrado no topo (e o painel avisa quando um ano está
incompleto); altas em verde-azulado e quedas em vermelho saem em lados opostos do zero, então a cor nunca é a
única pista; no modal, valor e peso aparecem lado a lado porque a distância entre os dois é o que
interessa; cada ano mantém a mesma cor ao filtrar a evolução mensal. As cores passaram pela
verificação de contraste e de daltonismo da skill `dataviz`.

## Dados

Não estão no repositório (≈1,3 GB). Baixe de
<https://www.gov.br/mdic/pt-br/assuntos/comercio-exterior/estatisticas/base-de-dados-bruta>:

| Arquivo | Pasta |
|---|---|
| `EXP_AAAA.csv`, `IMP_AAAA.csv` (seção NCM) | `dados/brutos/` |
| `NCM.csv`, `PAIS.csv`, `UF.csv`, `VIA.csv`, `URF.csv` | `dados/tabelas/` |

Ao testar com os anos de 2022 a 2026: ~19 milhões de linhas, carga em ~7 s e banco de ~330 MB
(medido em um MacBook, será diferente na sua máquina). Uma consulta típica leva ~0,1 s.

## Decisões que importam para o resultado

1. **Mesmo período dos dois lados.** Se um dos anos está incompleto (hoje, 2026 vai só até
   novembro), `crescimento` compara apenas os meses que existem nos dois anos. Comparar um ano
   fechado com um parcial daria "queda" falsa. `comex info` avisa quais anos estão incompletos.
2. **Filtro de base mínima** (`--min-fob`, padrão US$ 100 mil no ano-base). Sem ele, o topo do
   ranking se enche de NCMs que quase não existiam (+50.000% sobre US$ 10). NCMs sem movimento no
   ano-base ficam com variação percentual vazia (`-`), nunca com divisão por zero.
3. **Códigos como texto.** NCM, país, via e URF mantêm os zeros à esquerda (`0917800`).
4. **Validação na carga.** Um arquivo `EXP_2024.csv` com dados de outro ano é recusado, e
   recarregar um ano substitui os dados dele em vez de duplicar.
5. **SQL parametrizado.** Valores de filtro nunca são concatenados na consulta (há teste com
   tentativa de injeção).

## Limitações (leia antes de tirar conclusões)

- **É valor FOB em US$ correntes.** "Cresceu" pode ser preço (commodities) e não volume. Para ver
  volume, compare também o peso (`kg`), presente nas consultas `modal` e `paises`.
- **UF é a UF do produto, não a do porto** de embarque ou desembarque.
- **Crescimento do mercado não é oportunidade de cliente.** O dado mostra o que o país moveu, não
  quem compra ou vende. Serve para escolher onde prospectar, não para identificar contas.
- Os dados são divulgados mensalmente e **podem ser revisados** pelo MDIC; recarregue para
  atualizar.
- Não faz ajuste sazonal nem trata mudanças de classificação da NCM entre anos.

## Peculiaridades dos arquivos do MDIC encontradas ao carregar

Os testes cobrem cada uma, com o caso real:

- Tabelas auxiliares em **ISO-8859-1** (a movimentação é ASCII).
- Aspa solta dentro de descrição (NCM 40118010, pneu de 37") que um leitor de CSV estrito rejeita.
- Valores vazios como `NA` sem aspas (NCM 88069100, drones).
- Quebra de linha dentro de um campo entre aspas (NCM 15132911).
- Uma linha com FOB negativo (`IMP`, 2026, mês 10, NCM 83082000, US$ −1), mantida como veio.

## Validação

Os totais carregados batem com os números oficiais divulgados: exportações de US$ 334,1 bi (2022),
339,7 bi (2023) e 337,0 bi (2024); importações de US$ 240,8 bi (2023) e 262,9 bi (2024).
Nenhum código de NCM, país, via ou URF da movimentação ficou sem cadastro nas tabelas auxiliares.

## Testes

```bash
pytest -q     # 94 testes, com dados fictícios no mesmo formato dos arquivos reais
ruff check .
```

O CI (`.github/workflows/ci.yml`) roda lint e testes em Python 3.11 e 3.12.

## Estrutura

```
src/comex/carga.py       leitura dos CSVs e carga no DuckDB
src/comex/consultas.py   crescimento, modal, países, ranking por UF, série mensal
src/comex/cli.py         linha de comando
src/comex/painel.py      painel Streamlit
src/comex/formato.py     números e rótulos no padrão brasileiro
src/comex/interacao.py   leitura dos cliques nos gráficos
tests/                   testes (dados fictícios no formato real)
docs/                    capturas de tela do painel
dados/                   arquivos do MDIC e banco local (fora do Git)
```

## Próximos passos

- Comparação de volume (kg) junto com valor no ranking de crescimento, para separar efeito-preço
  de efeito-quantidade.
- Consulta por porto/URF com nome legível.
