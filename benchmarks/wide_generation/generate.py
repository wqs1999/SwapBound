"""用固定的随机种子复现数据集中的九条宽电路。"""
import argparse
import json
from pathlib import Path

import dual_witness_sparse as dual
import wide_sparse_candidates as single

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def generate(recipe):
    graphs = [json.loads((ROOT / 'topologies' / file).read_text(encoding='utf-8'))
              for file in recipe['topologies']]
    if recipe['generator'] == 'wide_sparse_candidates':
        text, _ = single.generate(graphs[0], recipe['n'], recipe['reference_swaps'], recipe['seed'])
    elif recipe['generator'] == 'dual_witness_sparse':
        text, _ = dual.generate(graphs, recipe['n'], recipe['glinks'], recipe['seed'])
    else:
        raise ValueError('unknown generator: ' + recipe['generator'])
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument('--all', action='store_true')
    choice.add_argument('--circuit', help='circuit name from recipes.json')
    parser.add_argument('--output', type=Path, required=True, help='output directory')
    args = parser.parse_args()
    recipes = json.loads((HERE / 'recipes.json').read_text(encoding='utf-8'))
    selected = recipes if args.all else [r for r in recipes if r['circuit'] == args.circuit]
    if not selected:
        parser.error('unknown circuit')
    args.output.mkdir(parents=True, exist_ok=True)
    for recipe in selected:
        target = args.output / (recipe['circuit'] + '.qasm')
        with target.open('x', encoding='utf-8', newline='\n') as stream:
            stream.write(generate(recipe))
        print(target)


if __name__ == '__main__':
    main()
