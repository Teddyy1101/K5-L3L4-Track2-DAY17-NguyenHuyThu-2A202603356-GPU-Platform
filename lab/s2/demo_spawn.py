"""Run me:  python run.py s2 spawn      (or: python -m lab.s2.demo_spawn)

The main guard lets spawned children import square without opening another pool.
"""
import multiprocessing as mp
import os
from concurrent.futures import ProcessPoolExecutor

def square(x):
    return x * x


if __name__ == "__main__":
    print(f"pid {os.getpid()} starting a pool")
    with ProcessPoolExecutor(2, mp_context=mp.get_context("spawn")) as pool:
        print(list(pool.map(square, range(8))))
