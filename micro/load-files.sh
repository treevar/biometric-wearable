DIR_PREFIX="./src"
FILES=("/lib" "/main.py" "/boot.py")

for f in ${FILES[@]}; do
    fullPath="${DIR_PREFIX}${f}"
    mpremote cp -r ${fullPath} :
done