import random
ALPHABET = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
def randStr(length=8):
    return ''.join(random.choice(ALPHABET) for _ in range(length))