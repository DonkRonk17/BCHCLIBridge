"""
BCH CLI Bridge - Package Setup

Persistent BCH connection service for CLI agents (CLIO, IRIS, PORTER).

Author: FORGE & ATLAS (Team Brain)
Owner: Logan Smith / Metaphy LLC
"""

from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as f:
    long_description = f.read()

setup(
    name="bchclibridge",
    version="1.0.0",
    description="Persistent BCH connection service for CLI agents",
    long_description=long_description,
    long_description_content_type="text/markdown",
    author="FORGE & ATLAS (Team Brain)",
    author_email="logan@metaphy.com",
    url="https://github.com/DonkRonk17/BCHCLIBridge",
    py_modules=["bchclibridge", "bch"],
    python_requires=">=3.8",
    install_requires=[
        "websockets>=11.0",
        "fastapi>=0.104.0",
        "uvicorn>=0.24.0",
        "requests>=2.28.0",
    ],
    extras_require={
        "dev": [
            "pytest>=7.0",
            "httpx>=0.24.0",
        ]
    },
    entry_points={
        "console_scripts": [
            "bchclibridge=bchclibridge:main",
            "bch=bch:main",
        ],
    },
    classifiers=[
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Topic :: Communications",
        "Topic :: Software Development :: Libraries :: Python Modules",
        "Intended Audience :: Developers",
        "Environment :: Console",
    ],
    keywords="bch websocket rest-api cli-bridge team-brain",
)
