import requests
import pandas as pd
import seaborn as sns
import matplotlib.pyplot as plt

# 1. Load the data from the API Use requests or pd.read_json to fetch data from this endpoint:
all_data = [] 
skip = 0
limit = 30

while skip < 100:
    print(skip)
    
    url = f'https://dummyjson.com/users?limit={limit}&skip={skip}'
    r = requests.get(url)
    data = r.json()
    users_list = data['users']
    df_part = pd.json_normalize(users_list)
    all_data.append(df_part)
    skip = skip + limit

df = pd.concat(all_data, ignore_index=True)
df = df.head(100)

print("Shape is:", df.shape)


# 2. Basic Data Exploration

# •Shape of the DataFrame (rows, columns) 
print(df.shape)  

# •List of all column names 
print(df.columns.tolist())  

# •Data types of each column (df.dtypes) 
print(df.dtypes) 

# •Number of missing values in each column (df.isnull().sum())
print(df.isnull().sum()) 

# •Number of duplicate rows (duplicated().sum()) 
print(df.duplicated().sum()) 

# •Summary statistics for numeric columns (describe()) 
print(df.describe())


# •Value counts for important categorical columns (e.g. gender, bloodGroup, eyeColor, role, address.country)

print(df['gender'].value_counts())       
print(df['bloodGroup'].value_counts())  

print(df['eyeColor'].value_counts())    
print(df['role'].value_counts())       

if 'address.city' in df.columns:
    df.rename(columns={'address.city': 'city'}, inplace=True)  

print(df['address.country'].value_counts())


# 3. Data Cleaning / Preparation (if needed)

# Age with Mean, Height/Weight with Median
mean_age = df['age'].mean()
df['age'].fillna(mean_age, inplace=True)

median_height = df['height'].median()
df['height'].fillna(median_height, inplace=True)

median_weight = df['weight'].median()
df['weight'].fillna(median_weight, inplace=True)

# =========================================================================================================

# data visualization 


sns.set_style("whitegrid")

# Question 1: Average Age

avg_age = df['age'].mean()
print(" Average Age is:", avg_age)

plt.figure() 
sns.histplot(df['age'], kde=True)
plt.title("Age Distribution")
plt.xlabel("Age")
plt.show()

# Question 2: Average Age by Gender

print("2. Average Age by Gender:")
print(df.groupby('gender')['age'].mean())

plt.figure()
sns.barplot(data=df, x='gender', y='age')
plt.title("Average Age vs Gender")
plt.show()

# # Question 3: Users per Gender

print("3. Count of users per gender:")
print(df['gender'].value_counts())

plt.figure()
sns.countplot(data=df, x='gender')
plt.title("Number of Males and Females")
plt.show()

# # Question 4: Top Cities

print("4. Top cities:")
top_cities = df['city'].value_counts().head(10)
print(top_cities)

plt.figure(figsize=(10, 6)) # Make it a bit bigger to read names
sns.barplot(x=top_cities.values, y=top_cities.index)
plt.title("Top 10 Cities")
plt.show()

# # Question 5: Height and Weight Relationship

plt.figure()
sns.scatterplot(data=df, x='age', y='weight', hue='gender')
plt.title("Relationship: Age vs Weight")
plt.show()


df.to_csv('users.csv', index=False)
print("File saved as users.csv")
