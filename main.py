import os

from dotenv import load_dotenv
from openai import OpenAI

def main():
    load_dotenv()

    client = OpenAI(
        api_key=os.environ.get('OPENAI_API_KEY')
    )


    response = client.responses.create(
        model='gpt-4o-mini',
        input=input("gpt-4o-mini >>> ")
    )
    print(response.output_text)
    print(response)

if __name__ == '__main__':
    main()
