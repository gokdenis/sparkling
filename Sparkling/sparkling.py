#!/usr/bin/env python3
"""Sparkling CLI. Keep the original module available for existing installations."""
import runpy

if __name__ == '__main__':
    runpy.run_module('labport', run_name='__main__')
