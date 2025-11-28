import os

from dotenv import load_dotenv
from openai import OpenAI

def main():
    load_dotenv()

    client = OpenAI(
        api_key=os.environ.get('OPENAI_API_KEY')
    )


    response = client.responses.create(
        model='gpt-5.1-codex',
        input=input("vibe> ")
    )
    print(response.output_text)
    print(response)

if __name__ == '__main__':
    main()
