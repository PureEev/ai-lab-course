import argparse

from .quality import run_acceptance
from .results import render_markdown
from .workflow import SCENARIOS, run_case


def main():
    parser = argparse.ArgumentParser(description='Демо проверки договора на обучение')
    parser.add_argument('--scenario', choices=SCENARIOS, default='baseline')
    parser.add_argument('--check', action='store_true', help='Прогнать контрольные сценарии')
    args = parser.parse_args()
    if args.check:
        for scenario in run_acceptance():
            print(f'ОК — {scenario}')
        return
    for outcome in run_case(args.scenario):
        print(render_markdown(outcome), end='\n\n')


if __name__ == '__main__':
    main()
