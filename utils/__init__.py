import os

def get_output_directory(input_path):
    return os.path.dirname(input_path) or os.getcwd()

def ensure_directory_exists(path):
    dir_path = os.path.dirname(path) if os.path.isfile(path) else path
    if dir_path and not os.path.exists(dir_path):
        os.makedirs(dir_path)
    return True