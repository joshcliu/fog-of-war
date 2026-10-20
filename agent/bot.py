"""Fogitos entry point; currently delegates to MIT's uniform random starter.

This is a protocol-valid development baseline, not an Obscuro implementation.
Replace the policy here as belief tracking and search are added. The starter
uses observations and remembered rights only; it never reads replay truth.
"""
from uniform_random import main

if __name__ == "__main__":
    main()
